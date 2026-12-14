from paired import AA,LIMITS,EXTRA,HERE
from decision import schedule
import json
orders={s:{b:schedule(s,b)[:2] if b in EXTRA else schedule(s,b) for b in (AA if s=='aa' else list(LIMITS)+EXTRA)} for s in ('aa','prototype','candidate')}
(HERE/'orders.json').write_text(json.dumps(orders,indent=2)+'\n')
