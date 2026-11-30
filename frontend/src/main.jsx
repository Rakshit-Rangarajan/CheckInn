import {money,display,CurrencyPanel,BillingCurrency} from './currency.jsx';
import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import brand from './assets/checkinn-logo.webp';

const icons = {
  overview: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  rooms: 'M3 18v-8m18 8v-5a2 2 0 0 0-2-2H3m4 0V7h9l3 4M3 16h18',
  residents: 'M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2m14-6a4 4 0 0 1 4 4v2M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Zm4-4a4 4 0 0 1 0 8',
  fees: 'M4 6h16v12H4zM4 11h16M7 15h3',
  maintenance: 'm13 6 5-3 3 3-3 5-5 1-8 8-2-2 8-8z',
  access: 'M6 10h12v10H6zM8 10V7a4 4 0 1 1 8 0v3m-4 4v2',
  plus: 'M12 5v14M5 12h14',
  arrow: 'M4 12h15m-6-6 6 6-6 6',
  logout: 'M10 4H4v16h6m-2-8h13m-4-4 4 4-4 4',
  search: 'M15 15l5 5m-3-9a6 6 0 1 1-12 0 6 6 0 0 1 12 0Z',
};
function Icon({ name, size = 20 }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]} /></svg>;
}

const views = [
  ['overview', 'Overview', 'A live view of occupancy, fees, and maintenance.'],
  ['rooms', 'Rooms & beds', 'See availability and manage rooms across your hostel.'],
  ['residents', 'Residents', 'Register residents, assign beds, and view stay history.'],
  ['fees', 'Fees & payments', 'Manage charges, record collections, and download receipts.'],
  ['maintenance', 'Maintenance', 'Raise issues and follow them through to resolution.'],
  ['access', 'User access', 'Manage administrator, warden, and resident accounts.'],
];
const today = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
};
const displayDate = value => value ? new Date(value.slice(0, 10) + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '—';
const roomName = room => room ? `${room.building} · ${room.name}` : 'Unassigned';
const options = (items, label) => items.map(item => [item.id, label(item)]);
const plain = items => items.map(item => [item, item]);

async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
  const response = await fetch('/api/' + path, {
    method, headers: { 'Content-Type': 'application/json', 'X-CheckInn-Request': '1' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) {
    const detail = Array.isArray(result.detail)
      ? result.detail.map(item => `${item.loc.at(-1).replaceAll('_', ' ')} · ${item.msg}`).join(' ')
      : result.detail;
    throw Object.assign(new Error(detail || 'The request failed.'), { status: response.status });
  }
  return result;
}

function Logo() {
  return <img className="brand" src={brand} alt="CheckInn" width="640" height="213" />;
}
function Button({ children, icon, tone = 'primary', ...props }) {
  return <button className={'button ' + tone} {...props}>{icon && <Icon name={icon} size={17} />}{children}</button>;
}
function Badge({ children, tone = 'neutral' }) {
  return <span className={'badge ' + tone}>{children}</span>;
}
function Table({ headers, children, empty }) {
  if (!children.length) return <p className="empty">{empty}</p>;
  return <div className="table-scroll"><table><thead><tr>{headers.map(title => <th key={title} scope="col">{title}</th>)}</tr></thead>
    <tbody>{children}</tbody></table></div>;
}
function Panel({ title, action, children }) {
  return <section className="panel"><header><h2>{title}</h2>{action}</header>{children}</section>;
}

function Overview({ data, navigate, open }) {
  const resident = data.user.role === 'resident';
  const occupied = data.residents.filter(person => person.room_id);
  const total = data.rooms.reduce((sum, room) => sum + room.capacity, 0);
  const overdue = data.charges.filter(charge => charge.balance > 0 && charge.due < today()).reduce((sum, charge) => sum + charge.balance, 0);
  const requests = data.requests.filter(ticket => ticket.status !== 'Resolved');
  const buildings = [...new Set(data.rooms.map(room => room.building))];
  const current = data.stays.find(stay => !stay.ended);
  const percent = total ? Math.round(occupied.length * 100 / total) : 0;
  const metrics = resident ? [
    ['rooms', 'Current room', current ? current.room : 'Unassigned', current ? `${current.building} · Bed ${current.bed}` : 'No current bed'],
    ['fees', 'Overdue fees', money(overdue), 'Past the due date'],
    ['maintenance', 'Open requests', requests.length, 'Awaiting resolution'],
  ] : [
    ['rooms', 'Occupied beds', occupied.length, `of ${total} total beds`],
    ['overview', 'Available beds', total - occupied.length, `Across ${data.rooms.length} rooms`],
    ['fees', 'Overdue fees', money(overdue), 'Past the due date'],
    ['maintenance', 'Open requests', requests.length, 'Awaiting resolution'],
  ];
  return <>
    <section className="hero">
      <div><div className="hero-date">{new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })}</div>
        <h2>{resident ? `Welcome, ${data.residents[0]?.name || 'resident'}` : 'Hostel overview'}</h2>
        <p>{resident ? 'Your stay, fees, and maintenance requests.' : 'Track your beds, residents, and day-to-day operations.'}</p>
      </div>
      {!resident && <div className="hero-actions"><Button tone="hero-button" icon="plus" onClick={() => open('resident')}>Register resident</Button>
        <Button tone="hero-outline" onClick={() => navigate('rooms')}>View rooms <Icon name="arrow" size={16} /></Button></div>}
    </section>
    <div className={'metrics ' + (resident ? 'three' : '')}>{metrics.map(([icon, label, value, note], i) => <article className="metric" key={label}>
      <div className={'metric-icon color-' + i}><Icon name={icon} /></div><p>{label}</p><strong>{value}</strong><small>{note}</small>
    </article>)}</div>
    <div className="overview-grid">
      {!resident && <Panel title="Occupancy by building" action={<button className="link" onClick={() => navigate('rooms')}>View rooms <Icon name="arrow" size={15} /></button>}>
        <div className="occupancy"><div className="ring" style={{ '--ratio': percent + '%' }}><div><strong>{percent}%</strong><small>occupied</small></div></div>
          <div className="buildings">{buildings.length ? buildings.map(building => {
            const rooms = data.rooms.filter(room => room.building === building);
            const capacity = rooms.reduce((sum, room) => sum + room.capacity, 0);
            const count = occupied.filter(person => rooms.some(room => room.id === person.room_id)).length;
            return <div key={building}><span>{building}</span><small>{count} / {capacity} beds</small><progress max={capacity} value={count}>{count} of {capacity}</progress></div>;
          }) : <p className="muted">Add a room to track occupancy.</p>}</div>
        </div>
      </Panel>}
      <Panel title="Recent maintenance" action={<button className="link" onClick={() => navigate('maintenance')}>View requests <Icon name="arrow" size={15} /></button>}>
        <div className="recent">{data.requests.length ? data.requests.slice(0, 3).map(ticket => <div className="recent-row" key={ticket.id}>
          <span className="recent-icon"><Icon name="maintenance" size={17} /></span><div><strong>{ticket.title}</strong><small>{ticket.room ? 'Room ' + ticket.room + ' · ' : ''}{ticket.resident}</small></div>
          <Badge tone={ticket.status === 'Open' ? 'orange' : ticket.status === 'Resolved' ? 'green' : 'blue'}>{ticket.status}</Badge>
        </div>) : <p className="empty">No maintenance requests yet.</p>}</div>
      </Panel>
    </div>
  </>;
}

function Rooms({ data, open }) {
  const [search, setSearch] = useState('');
  const filtered = data.rooms.filter(room => `${room.building} ${room.floor} ${room.name}`.toLowerCase().includes(search.toLowerCase()));
  return <><div className="toolbar"><Search value={search} onChange={setSearch} placeholder="Search rooms or buildings" />
    <Button icon="plus" onClick={() => open('room')}>Add room</Button></div>
    <div className="room-grid">{filtered.map(room => {
      const byBed = new Map(data.residents.filter(person => person.room_id === room.id).map(person => [person.bed, person.name]));
      return <article className="panel room" key={room.id}><header>
        <div><small>{room.building} · Floor {room.floor}</small><h2>Room {room.name}</h2></div>
        <button className="link" onClick={() => open('room', room)}>Edit</button></header>
        <div className="room-body"><Badge tone={byBed.size === room.capacity ? 'orange' : 'green'}>{room.capacity - byBed.size} available</Badge>
        <div className="beds">{Array.from({ length: room.capacity }, (_, index) => index + 1).map(bed =>
          <div className={byBed.has(bed) ? 'occupied' : ''} key={bed}><Icon name="rooms" size={17} /><strong>Bed {bed}</strong><small>{byBed.get(bed) || 'Available'}</small></div>)}</div></div>
      </article>;
    })}</div>{!filtered.length && <p className="empty">{search ? 'No matching rooms.' : 'No rooms yet. Add your first room to get started.'}</p>}</>;
}
function Search({ value, onChange, placeholder }) {
  return <label className="search"><Icon name="search" size={17} /><input type="search" aria-label={placeholder} placeholder={placeholder} value={value} onChange={event => onChange(event.target.value)} /></label>;
}
function Residents({ data, open }) {
  const [search, setSearch] = useState('');
  return <><div className="toolbar"><Search value={search} onChange={setSearch} placeholder="Search residents" />
    <Button icon="plus" onClick={() => open('resident')}>Register resident</Button></div>
    <Panel title="Resident directory"><Table headers={['Resident', 'Room & bed', 'Status', 'Actions']} empty={search ? 'No matching residents.' : 'No residents yet.'}>
      {data.residents.filter(person => `${person.name} ${person.email}`.toLowerCase().includes(search.toLowerCase())).map(person => {
        const room = data.rooms.find(item => item.id === person.room_id);
        return <tr key={person.id}><td><strong>{person.name}</strong><small>{person.email}</small></td>
          <td>{roomName(room)}{room && <small>Bed {person.bed}</small>}</td>
          <td><Badge tone={room ? 'green' : 'neutral'}>{room ? 'Checked in' : person.checked_out ? 'Checked out' : 'Awaiting check-in'}</Badge></td>
          <td><div className="row-actions"><button className="link" onClick={() => open('placement', person)}>{room ? 'Transfer' : 'Assign bed'}</button>
            {room && <button className="link" onClick={() => open('checkout', person)}>Check out</button>}
            <button className="link" onClick={() => open('resident', person)}>Edit</button>
            <button className="link" onClick={() => open('history', person)}>History</button></div></td></tr>;
      })}
    </Table></Panel></>;
}
function Fees({ data, open }) {
  const staff = data.user.role !== 'resident';
  return <div className="stack"><Panel title="Charges" action={staff && <Button icon="plus" onClick={() => open('charge')}>Add charge</Button>}>
    <Table headers={['Resident', 'Type', 'Due date', 'Charge', 'Balance', 'Status', ...(staff ? ['Actions'] : [])]} empty="No charges yet.">
      {data.charges.map(charge => <tr key={charge.id}><td>{charge.resident}</td><td>{charge.kind}{charge.original_currency&&<small>{charge.original_currency} {charge.original_amount} at INR {charge.exchange_rate}</small>}</td><td>{displayDate(charge.due)}</td>
        <td>{money(charge.amount)}</td><td>{money(charge.balance)}</td>
        <td><Badge tone={!charge.balance ? 'green' : charge.due < today() ? 'orange' : 'neutral'}>
          {!charge.balance ? 'Paid' : charge.due < today() ? 'Overdue' : charge.paid ? 'Part paid' : 'Due'}</Badge></td>
        {staff && <td>{charge.balance > 0 && <button className="link" onClick={() => open('payment', charge)}>Record payment</button>}</td>}</tr>)}
    </Table></Panel>
    <Panel title="Payment history"><Table headers={['Receipt', 'Resident', 'Amount', 'Method', 'Date', 'Download']} empty="No payments recorded.">
      {data.payments.map(payment => <tr key={payment.id}><td>CI-{String(payment.id).padStart(6, '0')}</td><td>{payment.resident}</td>
        <td>{money(payment.amount)}</td><td>{payment.method}</td><td>{displayDate(payment.paid)}</td>
        <td><a className="link" href={`/api/payments/${payment.id}/receipt`}>Receipt</a></td></tr>)}
    </Table></Panel></div>;
}
function Maintenance({ data, open }) {
  return <Panel title="Maintenance requests" action={<Button icon="plus" onClick={() => open('ticket')}>New request</Button>}>
    <Table headers={['Issue', 'Resident', 'Room', 'Submitted', 'Status', ...(data.user.role !== 'resident' ? ['Actions'] : [])]} empty="No requests yet.">
      {data.requests.map(ticket => <tr key={ticket.id}><td><strong>{ticket.title}</strong><small className="ticket-detail">{ticket.details}</small></td>
        <td>{ticket.resident}</td><td>{ticket.room || '—'}</td><td>{displayDate(ticket.created)}</td>
        <td><Badge tone={ticket.status === 'Resolved' ? 'green' : ticket.status === 'Open' ? 'orange' : 'blue'}>{ticket.status}</Badge></td>
        {data.user.role !== 'resident' && <td><button className="link" onClick={() => open('status', ticket)}>Update</button></td>}</tr>)}
    </Table>
  </Panel>;
}
function Access({ data, open, demo }) {
  return <Panel title="Accounts" action={!demo && <Button icon="plus" onClick={() => open('account')}>Add account</Button>}>
    {demo && <p className="notice">Use the role selector to preview permissions. Account creation is available in a live workspace.</p>}
    <Table headers={['Username', 'Role', 'Linked resident']} empty="No accounts.">
      {data.users.map(user => <tr key={user.id}><td>{user.username}</td><td><Badge>{user.role}</Badge></td>
        <td>{data.residents.find(person => person.id === user.resident_id)?.name || '—'}</td></tr>)}
    </Table>
  </Panel>;
}

const field = (name, label, value = '', type = 'text', extra = {}) => ({ name, label, value, type, ...extra });
const select = (name, label, items, value = '') => field(name, label, value, 'select', { items });
function formFor({ type, record: r }, data) {
  const people = options(data.residents, person => person.name);
  const liveResidents = options(data.residents.filter(person => person.room_id), person => person.name);
  switch (type) {
    case 'room': return {
      title: r ? 'Edit room' : 'Add room', path: r ? `rooms/${r.id}` : 'rooms', method: r ? 'PUT' : 'POST',
      fields: [field('building', 'Building', r?.building), field('floor', 'Floor', r?.floor), field('name', 'Room number or name', r?.name),
        field('capacity', 'Number of beds', r?.capacity ?? 1, 'number', { min: 1, max: 100 })],
    };
    case 'resident': return {
      title: r ? 'Edit resident' : 'Register resident', path: r ? `residents/${r.id}` : 'residents', method: r ? 'PUT' : 'POST',
      fields: [field('name', 'Full name', r?.name), field('email', 'Email', r?.email, 'email'),
        field('phone', 'Phone', r?.phone, 'tel', { optional: true })],
    };
    case 'placement': return {
      title: r.room_id ? 'Transfer resident' : 'Assign bed', path: `residents/${r.id}/placement`, description: r.name,
      fields: [select('room_id', 'Room', options(data.rooms, roomName)), select('bed', 'Available bed', [])],
    };
    case 'checkout': return {
      title: 'Check out resident', path: `residents/${r.id}/checkout`, submit: 'Confirm check-out',
      description: `This will end ${r.name}’s current stay and release their bed. Their stay and payment history will still be available.`, fields: [],
    };
    case 'charge': return {
      title: 'Add charge', path: 'charges',
      fields: [select('resident_id', 'Resident', people), select('kind', 'Charge type', plain(['Rent', 'Deposit', 'Other']), 'Rent'),
        field('amount', 'Amount (₹)', '', 'number', { min: 0.01, step: 0.01 }), field('due', 'Due date', today(), 'date')],
    };
    case 'payment': return {
      title: 'Record payment', path: `charges/${r.id}/payments`, description: `${r.resident} · ${r.kind} · ${money(r.balance)} outstanding`,
      fields: [field('amount', 'Amount (₹)', Math.floor(r.balance / display.rate) / 100, 'number', { min: 0.01, step: 0.01 }),
        select('method', 'Payment method', plain(['Cash', 'UPI', 'Bank transfer', 'Card', 'Other']), 'UPI')],
    };
    case 'ticket': return {
      title: 'New maintenance request', path: 'requests',
      fields: [...(data.user.role === 'resident' ? [] : [select('resident_id', 'Resident', liveResidents)]),
        field('title', 'Issue title'), field('details', 'Details', '', 'textarea', { maxLength: 2000 })],
    };
    case 'status': return {
      title: 'Update request', path: `requests/${r.id}`, method: 'PUT', description: r.title,
      fields: [select('status', 'Status', plain(['Open', 'In progress', 'Resolved']), r.status)],
    };
    case 'account': return {
      title: 'Add account', path: 'users',
      fields: [field('username', 'Username'), field('password', 'Password (at least 12 characters)', '', 'password', { minLength: 12, maxLength: 128 }),
        select('role', 'Role', plain(['warden', 'resident', 'admin']), 'warden'), select('resident_id', 'Linked resident', people)],
    };
    default: return { title: 'Stay history', description: r.name, fields: [] };
  }
}

function Dialog({ modal, data, close, updated }) {
  const form = formFor(modal, data);
  const [fx,setFx]=useState({currency:display.code,rate:display.rate});
  const billing=['charge','payment'].includes(modal.type);
  const [values, setValues] = useState(() => Object.fromEntries(form.fields.map(item => [item.name, item.value])));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const dialog = React.useRef(null);
  useEffect(() => {
    dialog.current.showModal();
  }, []);
  let fields = form.fields;
  if (modal.type === 'placement') {
    const room = data.rooms.find(item => item.id === Number(values.room_id));
    const occupied = new Set(data.residents.filter(person => person.room_id === room?.id).map(person => person.bed));
    const free = Array.from({ length: room?.capacity || 0 }, (_, i) => i + 1).filter(bed => !occupied.has(bed));
    fields = [fields[0], select('bed', 'Available bed', free.map(bed => [bed, 'Bed ' + bed]))];
  }
  if (modal.type === 'account' && values.role !== 'resident') fields = fields.filter(item => item.name !== 'resident_id');

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    const payload = Object.fromEntries(fields.map(item => {
      const value = values[item.name] ?? '';
      return [item.name, /_id$|^bed$|^capacity$/.test(item.name) ? Number(value) : value];
    }));
    try {
      await api(form.path, billing ? {...payload,...fx} : payload, form.method || 'POST');
      updated();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }
  return <dialog ref={dialog} onCancel={event => { event.preventDefault(); if (!busy) close(); }} aria-labelledby="dialog-title">
    <header><h2 id="dialog-title">{form.title}</h2><button aria-label="Close dialog" className="close" disabled={busy} onClick={close}>×</button></header>
    {form.description && <p className="dialog-description">{form.description}</p>}
    {form.path ? <form onSubmit={submit}>
      {billing&&<BillingCurrency onChange={v=>{setFx(v);setValues(old=>({...old,amount:''}))}}/>}
      {billing&&values.amount&&fx.rate&&<output>Bill equivalent · INR {(Number(values.amount)*Number(fx.rate)).toFixed(2)}</output>}
      {fields.map(({ name, label, type, items, optional, ...props }) => {
        const input = { ...props, id: name, value: values[name] ?? '', required: !optional, disabled: busy,
          onChange: event => setValues(previous => ({ ...previous, [name]: event.target.value, ...(name === 'room_id' ? { bed: '' } : {}) })) };
        return <label className="field" key={name} htmlFor={name}>{billing&&name==='amount'?'Amount ('+fx.currency+')':label}
          {type === 'select' ? <select {...input}><option value="">{items.length ? 'Choose an option' : 'No options available'}</option>
            {items.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
            : type === 'textarea' ? <textarea {...input} rows={4} /> : <input type={type} {...input} />}
        </label>;
      })}
      {error && <p className="error" role="alert">{error}</p>}
      <footer><Button type="button" tone="secondary" onClick={close} disabled={busy}>Cancel</Button>
        <Button type="submit" disabled={busy}>{busy ? 'Saving…' : form.submit || 'Save'}</Button></footer>
    </form> : <Table headers={['Room', 'Bed', 'From', 'To']} empty="No stays recorded.">
      {data.stays.filter(stay => stay.resident_id === modal.record.id).map(stay => <tr key={stay.id}><td>{stay.building} · {stay.room}</td>
        <td>{stay.bed}</td><td>{displayDate(stay.started)}</td><td>{stay.ended ? displayDate(stay.ended) : 'Current'}</td></tr>)}
    </Table>}
  </dialog>;
}

function Entry({ demo, enter, error, busy }) {
  function signIn(event) {
    event.preventDefault();
    enter('login', Object.fromEntries(new FormData(event.currentTarget)));
  }
  return <main className="entry"><section className="entry-panel"><Logo />
    <h1>{demo ? 'Welcome to CheckInn' : 'Sign in to CheckInn'}</h1>
    <p>{demo ? 'Explore hostel operations with sample rooms, residents, fees, and maintenance requests.' : 'Use your workspace account to continue.'}</p>
    {error && <p className="error" role="alert">{error}</p>}
    {demo ? <><Button icon="arrow" onClick={() => enter('demo', {})} disabled={busy}>{busy ? 'Opening…' : 'Open demo workspace'}</Button>
      <small>Use sample information. Changes are temporary.</small></> :
      <form onSubmit={signIn}><label className="field">Username<input name="username" autoComplete="username" required maxLength={120} /></label>
        <label className="field">Password<input name="password" type="password" autoComplete="current-password" required maxLength={128} /></label>
        <Button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</Button></form>}
  </section></main>;
}

function App() {
  const [,refreshCurrency]=useState(0);
  const [config, setConfig] = useState(null);
  const [data, setData] = useState(null);
  const [view, setView] = useState('overview');
  const [modal, setModal] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState('');

  async function refresh() {
    try {
      setData(await api('workspace'));
    } catch (err) {
      if (err.status !== 401) throw err;
      setData(null);
    }
  }
  useEffect(() => {
    api('config').then(setConfig).then(refresh).catch(err => setError(err.message)).finally(() => setLoading(false));
  }, []);

  async function enter(path, payload) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await api(path, payload);
      setView('overview');
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  async function updated() {
    setModal(null);
    setError('');
    setNotice('Changes saved.');
    try {
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  }
  function navigate(next) {
    setView(next);
    setNotice('');
  }

  if (loading) return <div className="loading" role="status">Loading CheckInn…</div>;
  if (!data) return <Entry demo={config?.demo} enter={enter} error={error} busy={busy} />;
  const role = data.user.role;
  const allowed = views.filter(([key]) => key === 'access' ? role === 'admin' : role !== 'resident' || !['rooms', 'residents'].includes(key));
  const [current, label, subtitle] = allowed.find(([key]) => key === view) || allowed[0];
  const components = { overview: Overview, rooms: Rooms, residents: Residents, fees: Fees, maintenance: Maintenance, access: Access };
  const Page = components[current];

  return <div className="shell">
    <aside className="sidebar">
      <Logo />
      <nav aria-label="Workspace">{allowed.map(([key, title]) => <button key={key} aria-current={current === key ? 'page' : undefined} onClick={() => navigate(key)}>
        <Icon name={key} size={19} /><span>{title}</span></button>)}</nav>
      <div className="sidebar-bottom"><div className="avatar">{data.user.username.replace(/^demo-/, '').slice(0, 2).toUpperCase()}</div>
        <div><strong>{config?.demo ? 'Demo workspace' : data.user.username}</strong><small>{role}</small></div>
        <button className="signout" aria-label="Sign out" title="Sign out" onClick={() => enter('logout', {})} disabled={busy}><Icon name="logout" size={19} /></button></div>
    </aside>
    <main className="main"><CurrencyPanel onApply={()=>refreshCurrency(n=>n+1)}/>
      <header className="page-header"><div><h1>{label}</h1><p>{subtitle}</p></div>
        {config?.demo && <label className="role-switch">Preview as <select aria-label="Preview as" value={role}
          disabled={busy} onChange={event => enter('demo/' + event.target.value, {})}>
          <option value="admin">Admin</option><option value="warden">Warden</option><option value="resident">Resident</option>
        </select></label>}
      </header>
      {config?.demo && <p className="demo-banner"><strong>Demo workspace</strong><span>Use sample information. Changes are temporary.</span></p>}
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="save-notice" role="status">{notice}<button type="button" aria-label="Dismiss notification" onClick={() => setNotice('')}>×</button></p>}
      <Page key={current} data={data} navigate={navigate} open={(type, record) => setModal({ type, record })} demo={config?.demo} />
    </main>
    {modal && <Dialog modal={modal} data={data} close={() => setModal(null)} updated={updated} />}
  </div>;
}
createRoot(document.getElementById('root')).render(<App />);
