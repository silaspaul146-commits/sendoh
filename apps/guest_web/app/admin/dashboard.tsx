'use client';
import {useEffect, useState} from 'react';
import {Brand, GuestChrome, Icon} from '../components';
import {guestRequest, GuestRequestError} from '../guest-identity';
import {landingFonts} from '../fonts';

type Day = {day: string; volume: number; revenue: number; count: number};
type Row = {at: number; kind: string; ref: string; amount: number; paid: number; mobile_money: number; fees: number; sendoh: number; method: string};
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
  ['contributions_flagged', 'Contributions that don’t match the provider'],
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
  const [sys, setSys] = useState<SystemView | null>(null);
  const [view, setView] = useState<'business' | 'system'>('business');
  const [busy, setBusy] = useState(false);
  const [state, setState] = useState<'loading' | 'signin' | 'hidden' | 'ready' | 'error'>('loading');
  async function load(d = days) {
    setBusy(true);
    try {
      const [o, s] = await Promise.all([guestRequest({action: 'admin-overview', days: d}),
        guestRequest({action: 'admin-system', days: d})]);
      setData(o); setSys(s);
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
        : state === 'hidden' ? <p>This page isn’t available.</p>
        : <KeyForm onOpen={() => load()}/>}
    </div></section></GuestChrome>;
  }

  return <div className={`admin ${landingFonts}`}>
    <header className="admin-top">
      <a href="/" aria-label="Sendoh home"><Brand/></a>
      <div className="admin-tabs" role="tablist" aria-label="View">
        <button role="tab" aria-selected={view === 'business'} onClick={() => setView('business')}>Finances</button>
        <button role="tab" aria-selected={view === 'system'} onClick={() => setView('system')}>System</button>
      </div>
      <div className="admin-controls">
        {data?.mode === 'SANDBOX' && <span className="admin-badge" title="Payments run on MeSomb's sandbox until live payments are on.">Test money</span>}
        <div className="admin-range" role="group" aria-label="Period">
          {[7, 30, 90].map(d => <button key={d} aria-pressed={days === d}
            onClick={() => { setDays(d); void load(d); }}>{d}D</button>)}
        </div>
        <button className="admin-lock" onClick={async () => { await guestRequest({action: 'admin-logout'}).catch(() => null); setData(null); setSys(null); setState('signin'); }}>Lock</button>
        <button className={`admin-refresh${busy ? ' spin' : ''}`} onClick={() => void load()} aria-label="Refresh">
          <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M20 12a8 8 0 1 1-2.3-5.6M20 4v5h-5"/></svg>
        </button>
      </div>
    </header>
    {state === 'error' && <p className="error" role="alert">Couldn’t load the numbers. Try again.</p>}
    {view === 'business' ? data && <Body data={data}/> : sys && <System data={sys}/>}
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
      <h1>Finances</h1>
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

    <Ledger rows={data.recent} days={data.days}/>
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

type SystemView = {
  days: number; until: number;
  people: {total: number; new: number; new_change: Change; with_username: number; active_day: number;
    active_week: number; active_month: number; push_enabled: number; platforms: Record<string, number>};
  collections: {total: number; created: number; created_change: Change; active: number; closed: number;
    settled: number; draft: number; njangi: number; members: number; members_per_collection: number | null;
    invitations_sent: number; invitations_accepted: number; acceptance_rate: number | null};
  activity: {money_requests: number; near_codes: number; notifications: number;
    sms: Record<string, number>; push: Record<string, number>};
  health: {stage?: string; version?: string; commit?: string | null; push_configured?: boolean; otp_provider?: string;
    payments_live?: boolean; mesomb_connected?: boolean; last_mesomb_message: number | null;
    queues: Record<string, number>};
  daily: {day: string; signups: number; collections: number}[];
};
const pct = (a: number, b: number) => b ? `${Math.round(a / b * 100)}%` : '—';
const ago = (ts: number | null) => {
  if (!ts) return 'never';
  const s = Math.max(0, Math.floor(Date.now() / 1000) - ts);
  return s < 120 ? 'just now' : s < 7200 ? `${Math.round(s / 60)} min ago` : s < 172800 ? `${Math.round(s / 3600)} h ago` : `${Math.round(s / 86400)} days ago`;
};
const QUEUES: [string, string][] = [
  ['push_waiting', 'Notifications waiting over an hour'],
  ['payments_pending', 'Payments pending over an hour'],
  ['payouts_sending', 'Payouts sending over an hour'],
  ['in_review', 'Payments and payouts in review'],
];

/** How the system is used and whether it is healthy. */
function System({data}: {data: SystemView}) {
  const p = data.people, c = data.collections, a = data.activity, h = data.health;
  const smsSent = a.sms.SENT ?? 0, smsFailed = a.sms.FAILED ?? 0;
  const pushSent = a.push.SENT ?? 0, pushDead = a.push.DEAD ?? 0;
  const queues = QUEUES.filter(([k]) => (h.queues[k] ?? 0) > 0);
  const platforms = Object.entries(p.platforms).sort((x, y) => y[1] - x[1]);
  const platformTotal = platforms.reduce((n, [, v]) => n + v, 0);
  const NAMES: Record<string, string> = {android: 'Android', ios: 'iPhone', web: 'Web', other: 'Other'};
  return <main className="admin-main" id="main">
    <div className="admin-title"><h1>System</h1><p>last {data.days} days · {h.stage ?? ''}{h.commit ? ` · build ${h.commit.slice(0, 7)}` : ''}</p></div>

    <section className="admin-hero admin-hero-system">
      <div className="admin-hero-copy">
        <span className="admin-eyebrow">People</span>
        <strong className="admin-hero-number">{fmt.format(p.total)}</strong>
        <Delta value={p.new_change} label={`${fmt.format(p.new)} joined in ${data.days} days`} onDark/>
        <div className="admin-hero-stats">
          <div><span>Active today</span><b>{fmt.format(p.active_day)}</b></div>
          <div><span>This week</span><b>{fmt.format(p.active_week)}</b></div>
          <div><span>This month</span><b>{fmt.format(p.active_month)}</b></div>
        </div>
      </div>
      <Signups daily={data.daily}/>
    </section>

    <section className="admin-kpis" aria-label="Collections">
      <Kpi label="Collections created" value={fmt.format(c.created)} change={c.created_change} hint={`${fmt.format(c.total)} in total`}/>
      <Kpi label="Active collections" value={fmt.format(c.active)} change={undefined} hint={`${fmt.format(c.njangi)} njangis`}/>
      <Kpi label="Members" value={fmt.format(c.members)} change={undefined}
        hint={c.members_per_collection == null ? undefined : `${c.members_per_collection} per collection`}/>
      <Kpi label="Invitations accepted" value={c.acceptance_rate == null ? '—' : `${c.acceptance_rate}%`} change={undefined}
        hint={`${fmt.format(c.invitations_accepted)} of ${fmt.format(c.invitations_sent)}`}/>
    </section>

    <section className="admin-card">
      <h2>People</h2>
      <Stat label="Finished their profile" value={pct(p.with_username, p.total)} note={`${fmt.format(p.with_username)} with a @username`}/>
      <Stat label="Notifications on" value={pct(p.push_enabled, p.total)} note={`${fmt.format(p.push_enabled)} people`}/>
      <Stat label="Monthly active" value={pct(p.active_month, p.total)} note="signed in within 30 days"/>
      {platformTotal > 0 && <div className="admin-split">
        <span className="admin-split-title">Phones in use</span>
        <div className="admin-split-legend admin-platforms">{platforms.map(([k, v]) =>
          <span key={k}>{NAMES[k] ?? k} <b>{Math.round(v / platformTotal * 100)}%</b></span>)}</div>
      </div>}
    </section>

    <section className="admin-card">
      <h2>Collections</h2>
      <Stat label="Active" value={fmt.format(c.active)}/>
      <Stat label="Closed, waiting to send" value={fmt.format(c.closed)}/>
      <Stat label="Settled" value={fmt.format(c.settled)}/>
      {c.draft > 0 && <Stat label="Drafts" value={fmt.format(c.draft)}/>}
      <Stat label="Njangi rounds" value={fmt.format(c.njangi)}/>
    </section>

    <section className="admin-card">
      <h2>Activity</h2>
      <Stat label="Money requests" value={fmt.format(a.money_requests)}/>
      <Stat label="Pay-nearby codes" value={fmt.format(a.near_codes)}/>
      <Stat label="Notifications" value={fmt.format(a.notifications)}/>
      <Stat label="Push delivered" value={fmt.format(pushSent)} note={pushDead ? `${pushDead} couldn’t be delivered` : undefined} warn={pushDead > pushSent / 10 && pushDead > 0}/>
      <Stat label="SMS sent" value={fmt.format(smsSent)} note={smsFailed ? `${smsFailed} failed` : undefined} warn={smsFailed > 0}/>
    </section>

    <section className="admin-card admin-span-2">
      <h2>Health</h2>
      <div className="admin-health">
        <Check ok label="API" value={`up · v${h.version ?? ''}`}/>
        <Check ok={h.otp_provider === 'camoo' || h.otp_provider === 'infobip'} label="Sign-in codes"
          value={h.otp_provider === 'camoo' ? 'SMS (Camoo)' : h.otp_provider === 'infobip' ? 'SMS (Infobip)' : h.otp_provider === 'log' ? 'Shown on screen (testing)' : h.otp_provider ?? '—'}/>
        <Check ok={!!h.push_configured} label="Push notifications" value={h.push_configured ? 'On' : 'Off'}/>
        <Check ok={!!h.payments_live} label="Payments" value={h.payments_live ? 'Live' : h.mesomb_connected ? 'Sandbox (test money)' : 'Off'}/>
        <Check ok={!!h.last_mesomb_message} label="Last message from MeSomb" value={ago(h.last_mesomb_message)}/>
      </div>
    </section>

    <section className="admin-card">
      <h2>Queues</h2>
      {queues.length === 0
        ? <div className="admin-ok"><span><Icon name="check" size={18}/></span><div><b>All moving</b><p>Nothing stuck.</p></div></div>
        : queues.map(([k, label]) => <p key={k} className="admin-issue"><Icon name="info" size={17}/><span>{label}</span><b>{h.queues[k]}</b></p>)}
    </section>
  </main>;
}

function Check({ok, label, value}: {ok: boolean; label: string; value: string}) {
  return <div className={`admin-check ${ok ? 'ok' : 'wait'}`}>
    <span aria-hidden>{ok ? <Icon name="check" size={14}/> : <Icon name="clock" size={14}/>}</span>
    <div><small>{label}</small><b>{value}</b></div>
  </div>;
}

/** New accounts per day on the teal card. */
function Signups({daily}: {daily: SystemView['daily']}) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...daily.map(d => d.signups));
  const W = 560, H = 210, gap = 3, bw = W / Math.max(1, daily.length);
  const h = hover == null ? null : daily[hover];
  return <div className="admin-area">
    <div className="admin-area-head"><span>New accounts per day</span><span>peak {fmt.format(max)}</span></div>
    <div className="admin-area-plot">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={`New accounts per day, peak ${max}`} onMouseLeave={() => setHover(null)}>
        {daily.map((d, i) => {
          const bh = d.signups ? Math.max(3, d.signups / max * (H - 24)) : 0;
          return <g key={d.day} onMouseEnter={() => setHover(i)}>
            <rect x={i * bw} y="0" width={bw} height={H} fill="transparent"/>
            {bh > 0 && <path d={bar(i * bw + gap / 2, H, Math.max(1, bw - gap), bh)} fill="#fff" fillOpacity={hover === i ? 1 : .78}/>}
          </g>;
        })}
      </svg>
      {h && <div className="admin-tip light" style={{left: `${(hover! + .5) / daily.length * 100}%`}}>
        <b>{dayLabel(h.day)}</b><span>{h.signups} new accounts</span><small>{h.collections} collections created</small></div>}
    </div>
    <div className="admin-area-foot"><span>{dayLabel(daily[0]?.day ?? '')}</span><span>{dayLabel(daily[daily.length - 1]?.day ?? '')}</span></div>
  </div>;
}

/** Every transaction and how its money splits: what the payer paid, Mobile Money's part, Sendoh's cut. */
function Ledger({rows, days}: {rows: Row[]; days: number}) {
  const money_rows = rows.filter(r => r.kind !== 'PAYOUT');
  const sum = (k: 'amount' | 'paid' | 'mobile_money' | 'sendoh') => money_rows.reduce((n, r) => n + r[k], 0);
  function download() {
    const head = 'when,what,reference,network,amount,payer_paid,mobile_money,sendoh_cut';
    const lines = rows.map(r => [new Date(r.at * 1000).toISOString(), KIND[r.kind] ?? r.kind, r.ref, r.method,
      r.amount, r.paid, r.mobile_money, r.sendoh].join(','));
    const a = document.createElement('a');
    a.href = 'data:text/csv;charset=utf-8,' + encodeURIComponent([head, ...lines].join('\n'));
    a.download = `sendoh-transactions-${days}d.csv`;
    a.click();
  }
  return <section className="admin-card admin-full">
    <div className="admin-card-head">
      <div><h2>Transactions</h2><p className="admin-note">Latest {rows.length} in the last {days} days · how each payment splits</p></div>
      {rows.length > 0 && <button className="admin-link" onClick={download}>Download CSV</button>}
    </div>
    {rows.length === 0 ? <p className="admin-note">No payments in this period.</p> :
      <div className="admin-table-wrap admin-ledger"><table className="admin-table">
        <thead><tr><th>When</th><th>What</th><th>Network</th><th className="num">Amount</th><th className="num">Payer paid</th>
          <th className="num">Mobile Money</th><th className="num">Sendoh’s cut</th></tr></thead>
        <tbody>{rows.map(r => <tr key={r.kind + r.ref}>
          <td>{when(r.at)}</td>
          <td><span className="admin-kind">{KIND[r.kind] ?? r.kind}</span><small className="mono">{r.ref}</small></td>
          <td>{r.method === 'MTN' ? 'MTN' : r.method === 'ORANGE' ? 'Orange' : r.method}</td>
          <td className="num strong">{money(r.amount)}</td>
          <td className="num">{r.kind === 'PAYOUT' ? <span className="admin-muted">sent out</span> : money(r.paid)}</td>
          <td className="num">{money(r.mobile_money)}</td>
          <td className="num teal">{money(r.sendoh)}</td>
        </tr>)}</tbody>
        {money_rows.length > 0 && <tfoot><tr>
          <td colSpan={3}>Total for these payments</td>
          <td className="num">{money(sum('amount'))}</td><td className="num">{money(sum('paid'))}</td>
          <td className="num">{money(sum('mobile_money'))}</td><td className="num teal">{money(sum('sendoh'))}</td>
        </tr></tfoot>}
      </table></div>}
  </section>;
}

/** The private admin key, typed once per browser; the server remembers it for 30 days. */
function KeyForm({onOpen}: {onOpen: () => Promise<void>}) {
  const [key, setKey] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('');
  async function submit(e: React.FormEvent) {
    e.preventDefault(); if (busy) return;
    setBusy(true); setError('');
    try { await guestRequest({action: 'admin-key', key: key.trim()}); setKey(''); await onOpen(); }
    catch (err) { setError(err instanceof Error ? err.message : 'Please try again.'); }
    finally { setBusy(false); }
  }
  return <form onSubmit={submit}>
    <h2 className="question">Enter the admin key</h2>
    <p>Paste it once and let your phone save it. This device stays unlocked for 30 days; Lock forgets it.</p>
    {/* Lets phone password managers save the key and fill it with a fingerprint or Face ID. */}
    <input type="text" name="username" autoComplete="username" value="Sendoh admin" readOnly hidden/>
    <label className="field">Admin key<input type="password" name="password" value={key} onChange={e => setKey(e.target.value)}
      autoComplete="current-password" minLength={32} maxLength={200} required disabled={busy}/></label>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="screen-actions"><button className="button" disabled={busy}>{busy ? 'Please wait…' : 'Open dashboard'}</button></div>
  </form>;
}
