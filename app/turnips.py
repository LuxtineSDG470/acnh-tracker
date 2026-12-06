"""Local Stalk Market forecast from the documented ACNH price-generation rules.

References: https://mcpower.github.io/turnips/info/ and Ninji's reverse engineering.
Probabilities are numerical approximations (rate grid 0.001); ranges are
conservative interval envelopes, not guaranteed prices or independent draws.
No network, random sampling, or external dependencies are used.
"""
from functools import lru_cache
from math import ceil, floor
from datetime import timedelta
import json

PATTERNS = ('Fluctuating', 'Large spike', 'Decreasing', 'Small spike')
TRANSITIONS = ((.20,.30,.15,.35),(.50,.05,.20,.25),(.25,.45,.05,.25),(.45,.25,.15,.15))
BASE_PRIOR = tuple(n/13082 for n in (4530,3236,1931,3385))
SLOTS = tuple(f'{day} {period}' for day in ('Mon','Tue','Wed','Thu','Fri','Sat') for period in ('AM','PM'))
GRID = 1000


def initialize_turnip_advisor(db):
    """Add only forecast inputs; old weeks and purchase quantities remain intact."""
    columns = {r[1] for r in db.execute('PRAGMA table_info(turnip_weeks)')}
    for name, definition in (('previous_pattern','INTEGER'),('first_buy','INTEGER NOT NULL DEFAULT 0')):
        if name not in columns:
            db.execute(f'ALTER TABLE turnip_weeks ADD COLUMN {name} {definition}')


def parse_options(form):
    hint = form.get('previous_pattern','')
    if hint not in ('','0','1','2','3'):
        raise ValueError('Select a valid previous pattern.')
    first = form.get('first_buy','0')
    if first not in ('0','1'):
        raise ValueError('Invalid first-purchase setting.')
    return (int(hint) if hint else None), int(first)


def _intersect(a,b):
    return max(a[0],b[0]), min(a[1],b[1])


def _observed(price, base, tolerance, offset=0):
    if price is None:
        return float('-inf'), float('inf')
    return (price-offset-1-tolerance)/base, (price-offset+tolerance)/base


def _bells(bounds, base, offset=0):
    return ceil(bounds[0]*base-1e-8)+offset, ceil(bounds[1]*base-1e-8)+offset


def _uniform(a,b,obs):
    lo,hi = _intersect((a,b),obs)
    return max(0.,hi-lo)/(b-a)


def _mass_grid(lo,hi,obs):
    # Probability mass of each cell, including fractional endpoint cells.
    first,last=floor(lo*GRID),ceil(hi*GRID)
    return first,[max(0.,min(hi,obs[1],(k+1)/GRID)-max(lo,obs[0],k/GRID))/(hi-lo) for k in range(first,last)]


def _decay_likelihood(base, observed, initial, decrement, tolerance):
    """Constrain a decreasing run forward/backward, then integrate its likelihood."""
    lo,hi=initial; dmin,dmax=decrement
    n=len(observed)
    if not n: return 1.,()
    allowed=[_observed(p,base,tolerance) for p in observed]
    support=[]
    for a in allowed:
        lo,hi=_intersect((lo,hi),a)
        if lo>=hi: return 0.,()
        support.append((lo,hi)); lo-=dmax; hi-=dmin
    for i in range(n-2,-1,-1):
        lo,hi=support[i+1]
        support[i]=_intersect(support[i],(lo+dmin,hi+dmax))
        if support[i][0]>=support[i][1]: return 0.,()
    if all(p is None for p in observed):
        return 1.,tuple(_bells(s,base) for s in support)
    start,mass=_mass_grid(*initial,allowed[0])
    likelihood=sum(mass)
    if not likelihood: return 0.,()
    mass=[v/likelihood for v in mass]
    dmin,dmax=(round(v*GRID) for v in decrement)
    width=dmax-dmin
    for obs in allowed[1:]:
        prefix=[0.]
        for v in mass: prefix.append(prefix[-1]+v)
        old=start; start-=dmax
        next_mass=[]
        for k in range(start,old+len(mass)-dmin):
            # Convolution of midpoint bins with a uniform decrement.
            left=max(0,k+dmin-old); right=min(len(mass),k+dmax-old+1)
            amount=prefix[right]-prefix[left] if right>left else 0.
            if 0<=k+dmin-old<len(mass): amount-=.5*mass[k+dmin-old]
            if 0<=k+dmax-old<len(mass): amount-=.5*mass[k+dmax-old]
            coverage=max(0.,min(obs[1],(k+1)/GRID)-max(obs[0],k/GRID))*GRID
            next_mass.append(max(0.,amount)*coverage/width)
        total=sum(next_mass)
        if not total: return 0.,()
        likelihood*=total; mass=[v/total for v in next_mass]
    return likelihood,tuple(_bells(s,base) for s in support)


def _peak(base, observed, tolerance):
    # Small spike: the center's rate caps the two adjacent random prices.
    obs=[_observed(p,base,tolerance,offset=-1 if i!=1 else 0) for i,p in enumerate(observed)]
    lower,upper=_intersect((1.4,2.),obs[1]); lower=max(lower,obs[0][0],obs[2][0])
    if lower>=upper: return 0.,()
    weight=0.
    for k in range(floor(lower*GRID),ceil(upper*GRID)):
        a,b=max(lower,k/GRID),min(upper,(k+1)/GRID)
        if b<=a: continue
        rate=(a+b)/2
        weight+=(b-a)/.6*_uniform(1.4,rate,obs[0])*_uniform(1.4,rate,obs[2])
    bounds=[_intersect((1.4,upper),obs[0]),(lower,upper),_intersect((1.4,upper),obs[2])]
    return weight,tuple(_bells(b,base,-1 if i!=1 else 0) for i,b in enumerate(bounds))


# Layouts are independent phases of the 12 half-day slots. Phase weights
# reflect the game's random choice of dip lengths and spike starting slot.
def _layouts():
    high=('random',.9,1.4); low=('random',.4,.9)
    dip=('decay',.6,.8,.04,.10); decline=('decay',.85,.9,.03,.05)
    small_decline=('decay',.4,.9,.03,.05)
    for length in (2,3):
        for first in range(7):
            for last in range(7-first):
                yield 0,1/14/(7-first),((first,high),(length,dip),(7-first-last,high),(5-length,dip),(last,high))
    for start in range(1,8):
        yield 1,1/7,((start,decline),(1,high),(1,('random',1.4,2.)),(1,('random',2.,6.)),(1,('random',1.4,2.)),(1,high),(7-start,low))
    yield 2,1.,((12,decline),)
    for start in range(8):
        yield 3,1/8,((start,small_decline),(2,high),(3,('peak',)),(7-start,small_decline))


LAYOUTS=tuple(_layouts())


@lru_cache(maxsize=512)
def _forecast(base, prices, prior, first_buy, tolerance):
    weights=[0.]*4; mins=[None]*12; maxs=[None]*12
    @lru_cache(maxsize=None)
    def phase(b,obs,rule):
        if rule[0]=='decay': return _decay_likelihood(b,obs,rule[1:3],rule[3:],tolerance)
        if rule[0]=='peak': return _peak(b,obs,tolerance)
        probability=1.; bounds=[]
        for p in obs:
            allowed=_observed(p,b,tolerance)
            probability*=_uniform(*rule[1:],allowed)
            bounds.append(_bells(_intersect(rule[1:],allowed),b))
        return probability,tuple(bounds)
    bases=range(90,111) if first_buy or base is None else (base,)
    for b in bases:
        for pattern,weight,layout in LAYOUTS:
            w=weight*(float(pattern==3) if first_buy else prior[pattern])/len(bases)
            if not w: continue
            pos=0; ranges=[]
            for count,rule in layout:
                if not count: continue
                p,bounds=phase(b,prices[pos:pos+count],rule)
                w*=p
                if not w: break
                ranges.extend(bounds); pos+=count
            if not w: continue
            weights[pattern]+=w
            for i,(lo,hi) in enumerate(ranges):
                mins[i]=lo if mins[i] is None else min(mins[i],lo)
                maxs[i]=hi if maxs[i] is None else max(maxs[i],hi)
    total=sum(weights)
    if not total: return None
    return tuple(v/total for v in weights),tuple((p,p) if p is not None else (lo,hi) for p,lo,hi in zip(prices,mins,maxs)),tolerance


def forecast(base,prices,prior=BASE_PRIOR,first_buy=False):
    """Return approximate pattern probabilities and price envelopes, or no fit.

    Allow one Bell of rounding tolerance only if the strict model has no fit.
    """
    prices=tuple(prices)
    if len(prices)!=12 or (base is not None and not 90<=base<=110):
        raise ValueError('Invalid forecast inputs')
    for tolerance in (0,1):
        result=_forecast(base,prices,tuple(prior),bool(first_buy),tolerance)
        if result: return result
    return None


def previous_prior(db,uid,week,hint):
    if hint is not None: return TRANSITIONS[hint],f'Previous pattern: {PATTERNS[hint]}'
    row=db.execute('SELECT buy,prices,previous_pattern,first_buy FROM turnip_weeks WHERE user_id=? AND week=?',
                   (uid,(week-timedelta(days=7)).isoformat())).fetchone()
    if row:
        prices=json.loads(row[1])
        if any(p is not None for p in prices) or row[3]:
            result=forecast(row[0],prices,TRANSITIONS[row[2]] if row[2] is not None else BASE_PRIOR,row[3])
            if result:
                probs=result[0]
                prior=tuple(sum(probs[i]*TRANSITIONS[i][j] for i in range(4)) for j in range(4))
                return prior,'Previous week’s recorded prices used automatically'
    return BASE_PRIOR,'Previous pattern unknown; typical pattern probabilities used'


def selling_window(moment,week):
    """Last/current price slot in the game week, with standard shop hours."""
    day=moment.date()-timedelta(days=int(moment.hour<5))
    days=(day-week).days
    if days>6: return 12,False
    if days<1: return -1,False
    slot=(days-1)*2+int(moment.hour>=12 or moment.hour<5)
    # Before standard opening, today's AM quote is still a future opportunity.
    if 5<=moment.hour<8: slot-=1
    return slot,8<=moment.hour<22


def advice(result,current_slot,prices,quote_open=True):
    """Only compare current and future slots, never a missed historical high."""
    if not result: return None
    if current_slot>=12: return 'This selling week has ended.',None,None
    start=max(0,current_slot+1)
    future=[(i,*result[1][i]) for i in range(start,12)]
    if not future:
        return ('Last selling window. Sell before the shop closes if you still have turnips.' if quote_open else 'No later selling window this week. Check whether your shop is still open.'),None,None
    maximum=max(row[2] for row in future)
    best_slots=', '.join(SLOTS[i] for i,lo,hi in future if hi==maximum)
    current=prices[current_slot] if current_slot>=0 and quote_open else None
    if not quote_open:
        message="The shop may be closed. Check the next selling window."
    elif current_slot>=0 and current is None:
        message='Enter the current quote to compare it with future selling windows.'
    elif current is not None and current>=maximum:
        message='No higher future price in this model. Consider selling at the current quote.'
    elif current is not None and max(row[1] for row in future)>current:
        message='A later window has a higher modeled lower bound. Consider waiting if the shop will be accessible.'
    else:
        message='A better price may be possible, but is not assured. Recheck after the next price change.'
    return message,maximum,best_slots
