'use client';
import {useEffect, useState} from 'react';
import {Brand, GuestChrome, Icon} from '../components';
import GuestIdentity, {guestRequest, GuestRequestError} from '../guest-identity';
import {landingFonts} from '../fonts';

type Day = {day: string; volume: number; revenue: number; count: number};
type Row = {at: number; kind: string; ref: string; amount: number; fees: number; sendoh: number; method: string};
type Totals = {volume: number; revenue: number; transactions: number; paying: number; new_users: number;
  collections_created: number; success_rate: number | null; failed: number; take_rate: number | null;
  average_payment: number | null; revenue_per_payment: number | null};
type Change = number | 'new' | null | undefined;
type Overview = {
  mode: string; days: number; since: number; until: number;
  totals: Totals; previous: Totals; change: Record<string, Change>;
  collections: {count: number; shares: number; sendoh: number; mobile_money_charged: number;
    mobile_money_confirmed: {payments: number; kept: number; rate: number | null}};
  person_payments: {count: number; sent: number; sendoh: number; mobile_money: number};
  payouts: {count: number; sent: number; sendoh: number};
  networks: Record<string, number>;
  held: {in_collections: number};
  all_time: {volume: number; users: number; collections: number; active_collections: number};
  attention: Record<string, number>;
  daily: Day[]; recent: Row[];
};

const fmt = new Intl.NumberFormat('en-US');
const money = (n: number) => `${fmt.format(n)} FCFA`;
const compact = (n: number) => n >= 1e9 ? `${+(n / 1e9).toFixed(2)}B` : n >= 1e6 ? `${+(n / 1e6).toFixed(2)}M`
  : n >= 1e4 ? `${+(n / 1e3).toFixed(1)}k` : fmt.format(n);
const dayLabel = (d: string) => new Date(d + 'T00:00:00Z').toLocaleDateString('en-GB', {day: 'numeric', month: 'short', timeZone: 'UTC'});
const when = (ts: number) => new Date(ts * 1000).toLocaleString('en-GB', {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'});
const KIND: Record<string, string> = {CONTRIBUTION: 'Contribution', PERSON_PAYMENT: 'Person payment', PAYOUT: 'Payout'};
const ATTENTION: [string, string][] = [
  ['pending_contributions', 'Contributions pending over an hour'],
  ['payouts_sending', 'Payouts sending over an hour'],
  ['payouts_in_review', 'Payouts in review'],
  ['person_payments_in_review', 'Person payments in review'],
  ['failed', 'Failed payments'],
  ['limit_reached', 'Refused by a daily limit'],
  ['payments_paused', 'Paused: many new people at once'],
];

/** Sendoh at a glance: growth, revenue, unit economics and trust. Only named accounts see it. */
export default function Dashboard() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<Overview | null>(null);
  const [busy, setBusy] = useState(false);
  const [state, setState] = useState<'loading' | 'signin' | 'hidden' | 'ready' | 'error'>('loading');
  async function load(d = days) {
    setBusy(true);
    try {
      setData(await guestRequest({action: 'admin-overview', days: d}));
      setState('ready');
    } catch (e) {
      if (e instanceof GuestRequestError && e.status === 401) setState('signin');
      else if (e instanceof GuestRequestError && e.status === 404) setState('hidden');
      else setState('error');
    } finally { setBusy(false); }
  }
  useEffect(() => { void load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (state === 'signin' || state === 'hidden' || (state === 'loading' && !data)) {
    return <GuestChrome><section className="screen"><header className="screen-header"><h1>Dashboard</h1></header><div className="screen-content">
      {state === 'loading' ? <p role="status">Loading…</p>
        : state === 'hidden' ? <p>This page isn’t available for this account.</p>
        : <><p>Sign in with your phone number.</p><GuestIdentity onVerified={() => load()}/></>}
    </div></section></GuestChrome>;
  }

  return <div className={`admin ${landingFonts}`}>
    <header className="admin-top">
      <a href="/" aria-label="Sendoh home"><Brand/></a>
      <div className="admin-controls">
        {data?.mode === 'SANDBOX' && <span className="admin-badge" title="Payments run on MeSomb's sandbox until live payments are on.">Test money</span>}
        <div className="admin-range" role="group" aria-label="Period">
          {[7, 30, 90].map(d => <button key={d} aria-pressed={days === d}
            onClick={() => { setDays(d); void load(d); }}>{d}D</button>)}
        </div>
        <button className={`admin-refresh${busy ? ' spin' : ''}`} onClick={() => void load()} aria-label="Refresh">
          <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M20 12a8 8 0 1 1-2.3-5.6M20 4v5h-5"/></svg>
        </button>
      </div>
    </header>
    {state === 'error' && <p className="error" role="alert">Couldn’t load the numbers. Try again.</p>}
    {data && <Body data={data}/>}
  </div>;
}

function Body({data}: {data: Overview}) {
  const t = data.totals, ch = data.change, c = data.collections, p = data.person_payments;
  const period = `${dayLabel(data.daily[0]?.day ?? '')} – ${dayLabel(data.daily[data.daily.length - 1]?.day ?? '')}`;
  const vs = `vs previous ${data.days} days`;
  const confirmed = c.mobile_money_confirmed;
  const issues = ATTENTION.filter(([k]) => (data.attention[k] ?? 0) > 0);
  return <main className="admin-main" id="main">
    <div className="admin-title">
      <h1>Sendoh at a glance</h1>
      <p>{period}</p>
    </div>

    <section className="admin-hero">
      <div className="admin-hero-copy">
        <span className="admin-eyebrow">Revenue</span>
        <strong className="admin-hero-number">{money(t.revenue)}</strong>
        <Delta value={ch.revenue} label={vs} onDark/>
        <div className="admin-hero-stats">
          <div><span>Money moved</span><b>{compact(t.volume)} FCFA</b><Delta value={ch.volume} onDark/></div>
          <div><span>Take rate</span><b>{t.take_rate == null ? '—' : `${t.take_rate}%`}</b></div>
          <div><span>All-time volume</span><b>{compact(data.all_time.volume)} FCFA</b></div>
        </div>
      </div>
      <Area daily={data.daily}/>
    </section>

    <section className="admin-kpis" aria-label="Key numbers">
      <Kpi label="Payments" value={fmt.format(t.transactions)} change={ch.transactions}/>
      <Kpi label="People paying" value={fmt.format(t.paying)} change={ch.paying}/>
      <Kpi label="New accounts" value={fmt.format(t.new_users)} change={ch.new_users} hint={`${fmt.format(data.all_time.users)} in total`}/>
      <Kpi label="Payment success" value={t.success_rate == null ? '—' : `${t.success_rate}%`}
        change={ch.success_rate} points hint={t.failed ? `${t.failed} failed` : 'no failures'}/>
    </section>

    <section className="admin-card admin-span-2">
      <Bars daily={data.daily}/>
    </section>

    <section className="admin-card">
      <h2>Unit economics</h2>
      <Stat label="Average payment" value={t.average_payment == null ? '—' : money(t.average_payment)}/>
      <Stat label="Revenue per payment" value={t.revenue_per_payment == null ? '—' : money(t.revenue_per_payment)}/>
      <Stat label="Sendoh fee" value="0.7%" note="min 25 · max 10,000 FCFA"/>
      <Stat label="MeSomb’s confirmed cut" value={confirmed.rate == null ? '—' : `${confirmed.rate}%`}
        note={confirmed.payments ? `of ${fmt.format(confirmed.payments)} payments · fees cover 3%` : 'none confirmed yet'}
        warn={confirmed.rate != null && confirmed.rate > 3}/>
    </section>

    <section className="admin-card">
      <h2>Where money moves</h2>
      <Split title="Product" a={['Collections', c.shares]} b={['Person payments', p.sent]}/>
      <Split title="Network" a={['MTN MoMo', data.networks.MTN ?? 0]} b={['Orange Money', data.networks.ORANGE ?? 0]}/>
      <Stat label="Collections created" value={fmt.format(t.collections_created)} note={`${fmt.format(data.all_time.active_collections)} active now`}/>
    </section>

    <section className="admin-card admin-trust">
      <h2>Held for organisers</h2>
      <strong className="admin-big">{money(data.held.in_collections)}</strong>
      <p className="admin-note">Shares received and not yet sent out. Sendoh never spends it.</p>
      <Stat label="Paid out this period" value={money(data.payouts.sent)} note={`${data.payouts.count} payouts · free to send`}/>
      <Stat label="Revenue from collections" value={money(c.sendoh)} note={`${c.count} contributions`}/>
      {data.payouts.sendoh > 0 && <Stat label="From older payouts" value={money(data.payouts.sendoh)}/>}
    </section>

    <section className="admin-card">
      <h2>Needs a look</h2>
      {issues.length === 0
        ? <div className="admin-ok"><span><Icon name="check" size={18}/></span><div><b>All clear</b><p>Nothing waiting on you.</p></div></div>
        : issues.map(([k, label]) => <p key={k} className="admin-issue"><Icon name="info" size={17}/><span>{label}</span><b>{data.attention[k]}</b></p>)}
    </section>

    <section className="admin-card admin-full">
      <h2>Latest activity</h2>
      {data.recent.length === 0 ? <p className="admin-note">No payments in this period.</p> :
        <div className="admin-table-wrap"><table className="admin-table">
          <thead><tr><th>When</th><th>What</th><th>Network</th><th className="num">Amount</th><th className="num">Fees</th><th className="num">Sendoh</th></tr></thead>
          <tbody>{data.recent.map(r => <tr key={r.kind + r.ref}>
            <td>{when(r.at)}</td>
            <td><span className={`admin-kind ${r.kind.toLowerCase()}`}>{KIND[r.kind] ?? r.kind}</span><small className="mono">{r.ref}</small></td>
            <td>{r.method === 'MTN' ? 'MTN' : r.method === 'ORANGE' ? 'Orange' : r.method}</td>
            <td className="num strong">{money(r.amount)}</td><td className="num">{money(r.fees)}</td><td className="num teal">{money(r.sendoh)}</td>
          </tr>)}</tbody>
        </table></div>}
    </section>
  </main>;
}

function Delta({value, label, onDark, points}: {value: Change; label?: string; onDark?: boolean; points?: boolean}) {
  if (value === undefined || value === null) return label ? <span className={`admin-delta flat${onDark ? ' dark' : ''}`}>{label}</span> : null;
  const isNew = value === 'new';
  const up = isNew || (value as number) > 0, flat = value === 0;
  const text = isNew ? 'New' : `${up ? '+' : ''}${value}${points ? ' pts' : '%'}`;
  return <span className={`admin-delta ${flat ? 'flat' : up ? 'up' : 'down'}${onDark ? ' dark' : ''}`}>
    {!flat && <svg viewBox="0 0 12 12" width="10" height="10" aria-hidden><path d={up ? 'M6 2 11 9H1z' : 'M6 10 1 3h10z'} fill="currentColor"/></svg>}
    <b>{text}</b>{label && <span>{label}</span>}
    <span className="sr-only">{up ? 'up' : flat ? 'unchanged' : 'down'}</span>
  </span>;
}

function Kpi({label, value, change, hint, points}: {label: string; value: string; change: Change; hint?: string; points?: boolean}) {
  return <div className="admin-kpi"><span>{label}</span><strong>{value}</strong>
    <div className="admin-kpi-foot"><Delta value={change} points={points}/>{hint && <small>{hint}</small>}</div></div>;
}

function Stat({label, value, note, warn}: {label: string; value: string; note?: string; warn?: boolean}) {
  return <div className="admin-stat"><span>{label}{note && <small>{note}</small>}</span><b className={warn ? 'warn' : ''}>{value}</b></div>;
}

/** Two parts of a whole, labelled directly so colour never carries the meaning alone. */
function Split({title, a, b}: {title: string; a: [string, number]; b: [string, number]}) {
  const total = a[1] + b[1];
  const pa = total ? Math.round(a[1] / total * 100) : 0;
  return <div className="admin-split">
    <span className="admin-split-title">{title}</span>
    {total === 0 ? <div className="admin-split-bar empty"/> :
      <div className="admin-split-bar" role="img" aria-label={`${a[0]} ${pa}%, ${b[0]} ${100 - pa}%`}>
        {pa > 0 && <i className="a" style={{flexGrow: a[1]}}/>}{pa < 100 && <i className="b" style={{flexGrow: b[1]}}/>}
      </div>}
    <div className="admin-split-legend">
      <span><i className="a"/>{a[0]} <b>{total ? `${pa}%` : '—'}</b></span>
      <span><i className="b"/>{b[0]} <b>{total ? `${100 - pa}%` : '—'}</b></span>
    </div>
  </div>;
}

/** Money moved per day, on the teal card: one line, a crosshair and a tooltip. */
function Area({daily}: {daily: Day[]}) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 560, H = 210, pad = 6;
  const max = Math.max(1, ...daily.map(d => d.volume));
  const n = Math.max(1, daily.length - 1);
  const pts = daily.map((d, i) => [i / n * W, H - pad - d.volume / max * (H - pad * 2 - 18)] as const);
  const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join('');
  const area = `${line}L${W},${H}L0,${H}Z`;
  const h = hover == null ? null : daily[hover];
  return <div className="admin-area">
    <div className="admin-area-head"><span>Money moved per day</span><span>peak {compact(max)} FCFA</span></div>
    <div className="admin-area-plot">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={`Money moved per day, peak ${money(max)}`}
        onMouseMove={e => { const r = e.currentTarget.getBoundingClientRect(); setHover(Math.round((e.clientX - r.left) / r.width * n)); }}
        onMouseLeave={() => setHover(null)}>
        <defs><linearGradient id="admin-fill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity=".28"/><stop offset="1" stopColor="#fff" stopOpacity="0"/>
        </linearGradient></defs>
        <path d={area} fill="url(#admin-fill)"/>
        <path d={line} fill="none" stroke="#fff" strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round"/>
        {hover != null && <line x1={pts[hover][0]} x2={pts[hover][0]} y1="0" y2={H} stroke="#fff" strokeOpacity=".45" vectorEffect="non-scaling-stroke"/>}
      </svg>
      {hover != null && <span className="admin-dot" style={{left: `${pts[hover][0] / W * 100}%`, top: `${pts[hover][1] / H * 100}%`}}/>}
      {h && <div className="admin-tip light" style={{left: `${pts[hover!][0] / W * 100}%`}}>
        <b>{dayLabel(h.day)}</b><span>{money(h.volume)}</span><small>{h.count} payments</small></div>}
    </div>
    <div className="admin-area-foot"><span>{dayLabel(daily[0]?.day ?? '')}</span><span>{dayLabel(daily[daily.length - 1]?.day ?? '')}</span></div>
  </div>;
}

/** Sendoh revenue per day. */
function Bars({daily}: {daily: Day[]}) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const values = daily.map(d => d.revenue);
  const max = Math.max(1, ...values);
  const W = 720, H = 190, gap = 2, bw = W / daily.length;
  const h = hover == null ? null : daily[hover];
  return <>
    <div className="admin-card-head">
      <h2>Revenue per day</h2>
      <button className="admin-link" onClick={() => setTable(!table)}>{table ? 'Show chart' : 'Show as table'}</button>
    </div>
    {table ? <div className="admin-table-wrap admin-scroll"><table className="admin-table">
      <thead><tr><th>Day</th><th className="num">Revenue</th><th className="num">Money moved</th><th className="num">Payments</th></tr></thead>
      <tbody>{[...daily].reverse().filter(d => d.count || d.revenue).map(d => <tr key={d.day}>
        <td>{dayLabel(d.day)}</td><td className="num teal">{money(d.revenue)}</td><td className="num">{money(d.volume)}</td><td className="num">{d.count}</td>
      </tr>)}</tbody>
    </table></div> : <>
      <div className="admin-bars">
        <div className="admin-grid"><span>{compact(max)}</span><span>{compact(Math.round(max / 2))}</span><span>0</span></div>
        <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={`Revenue per day, highest ${money(max)}`}
          onMouseLeave={() => setHover(null)}>
          <line x1="0" x2={W} y1={H / 2} y2={H / 2} className="admin-gridline" vectorEffect="non-scaling-stroke"/>
          <line x1="0" x2={W} y1={H - .5} y2={H - .5} className="admin-base" vectorEffect="non-scaling-stroke"/>
          {daily.map((d, i) => {
            const bh = values[i] === 0 ? 0 : Math.max(3, values[i] / max * (H - 4));
            return <g key={d.day} onMouseEnter={() => setHover(i)}>
              <rect x={i * bw} y="0" width={bw} height={H} fill="transparent"/>
              {bh > 0 && <path className={hover === i ? 'bar on' : 'bar'} d={bar(i * bw + gap / 2, H, Math.max(1, bw - gap), bh)}/>}
            </g>;
          })}
        </svg>
        {h && <div className="admin-tip" style={{left: `calc(52px + (100% - 52px) * ${(hover! + .5) / daily.length})`}}>
          <b>{dayLabel(h.day)}</b><span>{money(h.revenue)}</span><small>{h.count} payments</small></div>}
      </div>
      <div className="admin-axis-x"><span>{dayLabel(daily[0]?.day ?? '')}</span><span>{dayLabel(daily[daily.length - 1]?.day ?? '')}</span></div>
    </>}
  </>;
}

/** A bar with 4px rounded top corners, anchored to the baseline. */
function bar(x: number, base: number, w: number, h: number) {
  const r = Math.min(4, w / 2, h);
  const y = base - h;
  return `M${x},${base}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${base}Z`;
}
