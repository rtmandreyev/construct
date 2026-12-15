// Construct for Hermes Desktop: each built construct live in the chat; glTF models turnable, CAD files read back and
// model kits stepped through in their own viewers; a Constructs page (projects, examples to start from, tutorials);
// a NetLogo run's construct that grows while it runs; job progress in the status bar.
//
// A construct's page is several megabytes of self-contained HTML, more than a frame's address can carry. The agent
// half writes a small loader page beside it and hands the loader to the chat as the MEDIA file. This half shows the
// loader in a sandboxed frame, fetches the full page from the plugin's own backend (dashboard/plugin_api.py) and posts
// it to the loader, which replaces itself with it. The toolbar talks to the page the same way: a few validated
// messages that become the viewer's own keys. A kit's pages (its steps in 3D and its booklet) travel the same road.
//
// glTF models are drawn here with three.js (r180, MIT), bundled into this file at the marker below by
// scripts/hermes_plugin.py: it defines THREE_BUNDLE. Nothing is fetched from the network.
import * as sdk from '@hermes/plugin-sdk'
import * as React from 'react'
import { jsx, jsxs } from 'react/jsx-runtime'

// three.js, bundled in here by scripts/hermes_plugin.py (it defines THREE_BUNDLE; the repository's one copy is
// construct_hologram/viewer/three-bundle.min.js)
/*__THREE_BUNDLE__*/

const { useCallback, useEffect, useRef, useState } = React

const ID = 'construct'
const HUB = '/constructs'
const SLUG = /^[a-z0-9][a-z0-9-]{0,62}$/
const BUILD = /^\d{8}-\d{6}-[0-9a-f]{4}$/
const BUILD_ID = /^\d{8}-\d{6}-[0-9a-f]{4}$/
const SHOWN = /[\\/]shown[\\/]([a-z0-9][a-z0-9-]{0,62})[\\/](\d{8}-\d{6}-[0-9a-f]{4})[\\/](loader|construct)\.html$/
const SHOWN_KIT = /[\\/]shown[\\/]([a-z0-9][a-z0-9-]{0,62})[\\/]kits[\\/](\d{8}-\d{6}-[0-9a-f]{4})[\\/]loader\.html$/
const PAGE_MAX = 192 * 1024 * 1024
// a world too large to travel whole opens in pieces: the page asks for each (the loader relays), this half fetches
// that one file from the backend (/piece) and sends its bytes back; the page asks nearest the camera first
const PIECE_FILE = /^(?:p\d{4}(?:-\d{1,4})?\.bin|geometry\.json\.gz|solid\.json\.gz)$/
const PIECE_MAX = 25 * 1024 * 1024
const LOADER_MAX = 256 * 1024
const MODEL_MAX = 48 * 1024 * 1024
const KEYS = new Set(['p', 's', 'r', 'm', 'l', 't', 'h', ' ', '1', '2', '3', '4', '5', '6', 'ArrowLeft', 'ArrowRight'])
const FRAME_BG = '#050205' // the construct's own night: the frame shows it before the page arrives
const CAD = /\.(step|stp|fcstd|stl|3mf|obj)$/i

let CTX = null

// ---------------------------------------------------------------------------- small helpers

function parsed(value) {
  if (value && typeof value === 'object') return value
  if (typeof value !== 'string' || value.length > 2_000_000) return null
  try {
    const v = JSON.parse(value)
    return v && typeof v === 'object' ? v : null
  } catch {
    return null
  }
}

function str(v, n) {
  return typeof v === 'string' ? v.slice(0, n || 200) : ''
}

function num(v) {
  return typeof v === 'number' && isFinite(v) ? v : null
}

// The build a media file belongs to: from the producing call's result, else from the file's own path.
function buildOf(file, result) {
  const r = parsed(result)
  const m = SHOWN.exec(String((file && file.path) || ''))
  if (m) {
    const same = r && r.project === m[1] && r.build === m[2]
    return { project: m[1], build: m[2], title: same ? str(r.title, 160) : '', parts: same ? num(r.parts) : null,
      jobId: r && /^[0-9a-f]{12}$/.test(String(r.job_id || '')) ? r.job_id : null }
  }
  return null
}

function rest(path, opts) {
  if (!CTX || typeof CTX.rest !== 'function') return Promise.reject(new Error('the plugin backend is not available'))
  return CTX.rest(path, opts)
}

function query(params) {
  return Object.keys(params).filter(k => params[k] !== undefined && params[k] !== null)
    .map(k => k + '=' + encodeURIComponent(params[k])).join('&')
}

function notify(kind, message) {
  try {
    if (sdk.host && typeof sdk.host.notify === 'function') sdk.host.notify({ kind, message })
  } catch {
    /* a host without toasts */
  }
}

// a thin bar that runs while the gateway works (a rebuild, an export, a picture): something is happening
// (its keyframes travel with it, inside the plugin's own markup: nothing is added to Hermes's document)
function BusyBar() {
  return jsxs('div', { style: { position: 'relative', height: 2, overflow: 'hidden', borderRadius: 1, background: 'var(--ui-stroke-secondary)', width: '100%' },
    children: [jsx('style', { children: '@keyframes construct-busy{0%{transform:translateX(-100%)}100%{transform:translateX(250%)}}' }, 'k'),
      jsx('div', { style: { position: 'absolute', top: 0, bottom: 0, width: '40%', background: 'var(--ui-text-accent, #4deaff)',
        animation: 'construct-busy 1.3s ease-in-out infinite' } }, 'b')] })
}

// Full screen: the card opens again in a tab of Hermes's main workspace (the SDK's host.openWorkspace), which Hermes
// places, sizes and closes (its tab's Close, or Cmd/Ctrl+W) in either shell. Nothing of Hermes's own window is read.
// An older Hermes without it: the card grows in place in the chat (FULL_INLINE tall), never laid over the window.
const FULL_INLINE = '85vh'
function openWhole(id, title, render) {
  const host = sdk.host
  if (!host || typeof host.openWorkspace !== 'function') return false
  const exit = { close: null }
  try {
    exit.close = host.openWorkspace('construct-' + id, { title, minWidth: 480, render: () => render(() => exit.close && exit.close()) })
  } catch { return false }
  return true
}

// the height of the card's own root (a workspace tab sizes it): the picture takes what its bars leave
function useOwnHeight(on) {
  const ref = useRef(null)
  const [h, setH] = useState(0)
  useEffect(() => {
    const el = ref.current
    if (!on || !el) return undefined
    const read = () => setH(el.clientHeight || 0)
    read()
    if (typeof ResizeObserver !== 'function') return undefined
    const ro = new ResizeObserver(read)
    ro.observe(el)
    return () => ro.disconnect()
  }, [on])
  return [ref, h]
}

function errorText(err) {
  const text = String((err && (err.message || err.detail)) || err || 'unknown error')
  if (/413|too large/i.test(text)) return 'This page is too large to show in the chat; open it in a browser.'
  if (/404/.test(text)) return 'This is no longer kept (only the newest builds of a project are).'
  if (/not found|unavailable|refused|enabled/i.test(text)) return 'The Construct plugin backend is not running: enable the plugin and restart the gateway.'
  return text.slice(0, 240)
}

function listError(err) {
  // a page's list: a 404 means this profile's gateway has no Construct backend, not an expired build
  const text = String((err && (err.message || err.detail)) || err || '')
  if (/404|not found|unavailable|refused|enabled/i.test(text)) {
    let profile = ''
    try { profile = (sdk.host && sdk.host.state && sdk.host.state.profile && sdk.host.state.profile.get()) || '' } catch { profile = '' }
    return 'Construct is not enabled' + (profile ? ' in the profile "' + profile + '"' : ' here') +
      ': switch to a profile that has it, or enable the plugin there and restart the gateway.'
  }
  return errorText(err)
}

function plural(n, one) {
  return n === 1 ? '1 ' + one : String(n) + ' ' + one + 's'
}

function when(iso) {
  const d = new Date(String(iso || '').replace(/([+-]\d{2})(\d{2})$/, '$1:$2'))
  if (isNaN(d.getTime())) return ''
  try {
    return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(d)
  } catch {
    return d.toLocaleString()
  }
}

function sizeText(n) {
  if (typeof n !== 'number') return ''
  if (n < 1024) return n + ' bytes'
  if (n < 1048576) return (n / 1024).toFixed(1) + ' KB'
  return (n / 1048576).toFixed(1) + ' MB'
}

function sleep(ms) {
  return new Promise(resolve => (CTX ? CTX.setTimeout(resolve, ms) : resolve()))
}

function useBusy(sessionId) {
  const atom = sdk.host && sdk.host.state && sdk.host.state.busyBySession
  const busy = typeof sdk.useValue === 'function' && atom ? sdk.useValue(atom) : null
  return !!(sessionId && busy && busy[sessionId])
}

function dataUrlBuffer(url) {
  const comma = url.indexOf(',')
  if (!url.startsWith('data:') || comma < 0) throw new Error('not a data address')
  const head = url.slice(0, comma)
  const body = url.slice(comma + 1)
  if (!/;base64$/i.test(head)) return new TextEncoder().encode(decodeURIComponent(body)).buffer
  const bin = atob(body)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out.buffer
}

async function openPath(path) {
  if (!path || !CTX || !CTX.os) return
  const opened = typeof CTX.os.openExternal === 'function' ? await CTX.os.openExternal('file://' + encodeURI(path)) : false
  if (!opened && typeof CTX.os.revealPath === 'function') await CTX.os.revealPath(path)
}

async function revealPath(path) {
  if (path && CTX && CTX.os && typeof CTX.os.revealPath === 'function') await CTX.os.revealPath(path)
}

// A message to the agent in a fresh chat (the Start buttons). Falls back to the draft, then to the clipboard.
async function startChat(text) {
  const host = sdk.host
  const composer = host && host.composer
  try {
    if (host && typeof host.newChat === 'function') await host.newChat()
    else if (CTX && typeof CTX.runAction === 'function') await CTX.runAction('session.new')
  } catch {
    /* the composer below still answers, or the clipboard does */
  }
  if (composer && typeof composer.submit === 'function') {
    for (let i = 0; i < 10; i++) {
      await sleep(120 + 60 * i)
      try {
        if (composer.submit('new', text)) return true
      } catch {
        break
      }
    }
    try {
      if ((await composer.setDraft('new', text)) || (await composer.setDraft(null, text))) {
        notify('info', 'The message is in the composer: press Enter to start.')
        return true
      }
    } catch {
      /* no composer answered */
    }
  }
  const copied = CTX && CTX.os && typeof CTX.os.writeClipboard === 'function' ? await CTX.os.writeClipboard(text) : false
  notify('info', copied ? 'Copied the message: paste it into a new chat.' : 'Open a new chat and ask: ' + text.slice(0, 160))
  return false
}

// ---------------------------------------------------------------------------- styles (theme variables only)

const S = {
  card: { display: 'flex', flexDirection: 'column', width: '100%', maxWidth: 760, border: '1px solid var(--ui-stroke-secondary)',
    borderRadius: 10, overflow: 'hidden' },
  head: { display: 'flex', alignItems: 'center', gap: 8, padding: '7px 10px', minHeight: 34,
    borderBottom: '1px solid var(--ui-stroke-secondary)' },
  title: { fontSize: 13, fontWeight: 600, color: 'var(--ui-text-primary)', overflow: 'hidden', textOverflow: 'ellipsis',
    whiteSpace: 'nowrap', minWidth: 0 },
  meta: { fontSize: 11, color: 'var(--ui-text-tertiary)', whiteSpace: 'nowrap' },
  text: { fontSize: 12, color: 'var(--ui-text-secondary)', lineHeight: 1.45 },
  grow: { flex: '1 1 auto' },
  bar: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6, padding: '7px 10px',
    borderTop: '1px solid var(--ui-stroke-secondary)' },
  sep: { width: 1, alignSelf: 'stretch', margin: '2px 4px', background: 'var(--ui-stroke-secondary)' },
  frameBox: { position: 'relative', width: '100%', background: FRAME_BG },
  frame: { display: 'block', width: '100%', height: '100%', border: 0, background: FRAME_BG },
  // opaque, in the frame's own night: it covers the loader's own words instead of being drawn over them
  wait: { position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 24,
    textAlign: 'center', fontSize: 12, color: 'var(--ui-text-tertiary)', pointerEvents: 'none', background: FRAME_BG },
  tip: { position: 'absolute', left: 10, top: 10, padding: '3px 8px', borderRadius: 6, fontSize: 11, pointerEvents: 'none',
    background: 'var(--ui-surface-primary, rgba(0,0,0,.6))', color: 'var(--ui-text-primary)', border: '1px solid var(--ui-stroke-secondary)' },
  rows: { display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '3px 12px', padding: '10px 12px', fontSize: 12 },
  key: { color: 'var(--ui-text-tertiary)', whiteSpace: 'nowrap' },
  value: { color: 'var(--ui-text-secondary)', minWidth: 0, overflowWrap: 'anywhere' },
  chip: { display: 'inline-block', padding: '1px 7px', borderRadius: 10, fontSize: 10.5, border: '1px solid var(--ui-stroke-secondary)',
    color: 'var(--ui-text-secondary)', whiteSpace: 'nowrap' }
}

function button(active, disabled) {
  return {
    display: 'inline-flex', alignItems: 'center', gap: 5, height: 24, padding: '0 9px', fontSize: 12, lineHeight: '22px',
    borderRadius: 6, cursor: disabled ? 'default' : 'pointer', opacity: disabled ? 0.45 : 1, background: 'transparent',
    border: '1px solid ' + (active ? 'var(--ui-accent)' : 'var(--ui-stroke-secondary)'),
    color: active ? 'var(--ui-accent)' : 'var(--ui-text-secondary)', whiteSpace: 'nowrap'
  }
}

function Icon({ name }) {
  return typeof sdk.Codicon === 'function' ? jsx(sdk.Codicon, { name, 'aria-hidden': true, style: { fontSize: 13 } }) : null
}

function Button({ label, icon, title, active, disabled, onClick }) {
  return jsxs('button', {
    type: 'button', title: title || label, disabled: !!disabled, 'aria-pressed': active === undefined ? undefined : !!active,
    style: button(!!active, !!disabled), onClick,
    children: [icon ? jsx(Icon, { name: icon }) : null, label ? jsx('span', { children: label }) : null]
  })
}

// a few facts in a row, held apart by space (a date has commas of its own, so they are never joined by one)
function Spaced({ items }) {
  return jsx('span', { style: { display: 'inline-flex', flexWrap: 'wrap', columnGap: 14, rowGap: 2 },
    children: (items || []).filter(Boolean).map((t, i) => jsx('span', { children: t }, i)) })
}

function Head({ icon, title, meta, children }) {
  return jsxs('div', {
    style: Object.assign({}, S.head, { flexWrap: 'wrap', rowGap: 6 }),
    children: [
      jsx(Icon, { name: icon || 'symbol-structure' }),
      jsx('div', { style: S.title, title, children: title }),
      ...(meta || []).filter(Boolean).map((m, i) => jsx('div', { style: S.meta, children: m }, 'm' + i)),
      jsx('div', { style: S.grow }),
      children || null
    ]
  })
}

// ---------------------------------------------------------------------------- how it was made (behind the info button)

// Construct's own record of how a project was made, always; what each host recorded of it (tokens, model calls,
// tools, cost) only for the hosts the user agreed may be read. What was not recorded says so: nothing is guessed.
const NOT_RECORDED = 'not recorded'
const LABEL = { fontSize: 10.5, letterSpacing: '.08em', textTransform: 'uppercase', color: 'var(--ui-text-tertiary)', fontWeight: 600 }

function minutesText(s) {
  if (typeof s !== 'number') return null
  const m = Math.round(s / 60)
  return m >= 60 ? Math.floor(m / 60) + 'h ' + String(m % 60).padStart(2, '0') + 'm' : m + ' min'
}

function count(n) {
  return typeof n === 'number' ? Math.round(n).toLocaleString() : null
}

function usd(n) {
  return typeof n === 'number' ? '$' + (n >= 100 ? n.toFixed(0) : n.toFixed(2)) : null
}

function ROLE(r) {
  return r === 'critic' ? 'Critic' : 'Builder'
}

function Missing() {
  return jsx('span', { style: { color: 'var(--ui-text-tertiary)', fontStyle: 'italic' }, children: NOT_RECORDED })
}

// key and value pairs, the key small and quiet, the value in the text's own colour
function Pairs({ rows }) {
  return jsx('div', { style: { display: 'grid', gridTemplateColumns: 'minmax(110px, max-content) 1fr', gap: '6px 16px', fontSize: 12.5 },
    children: rows.filter(Boolean).flatMap(([k, v], i) => [
      jsx('div', { style: { color: 'var(--ui-text-tertiary)', whiteSpace: 'nowrap' }, children: k }, 'k' + i),
      jsx('div', { style: { color: 'var(--ui-text-primary)', minWidth: 0, overflowWrap: 'anywhere' }, children: v === null || v === undefined || v === '' ? jsx(Missing, {}) : v }, 'v' + i)]) })
}

function Section({ title, aside, children, first }) {
  return jsxs('div', { style: { padding: '14px 16px', borderTop: first ? 0 : '1px solid var(--ui-stroke-secondary)' }, children: [
    jsxs('div', { style: { display: 'flex', alignItems: 'baseline', gap: 12, marginBottom: 10 }, children: [
      jsx('div', { style: LABEL, children: title }), jsx('div', { style: S.grow }),
      aside ? jsx('div', { style: { fontSize: 11.5, color: 'var(--ui-text-tertiary)' }, children: aside }) : null] }),
    children] })
}

function Stat({ label, value, title }) {
  return jsxs('div', { title, style: { minWidth: 0 }, children: [
    jsx('div', { style: Object.assign({}, LABEL, { fontWeight: 500, letterSpacing: '.06em', marginBottom: 2 }), children: label }),
    jsx('div', { style: { fontSize: 13, color: value === null ? 'var(--ui-text-tertiary)' : 'var(--ui-text-primary)', fontStyle: value === null ? 'italic' : 'normal',
      fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }, children: value === null ? NOT_RECORDED : value })] })
}

function ownRows(o) {
  const scores = o.best_scores ? Object.keys(o.best_scores).map(k => k.replace(/_/g, ' ') + ' ' + o.best_scores[k]).join(', ') : null
  const byRole = role => o.models.filter(m => m.role === role).map(m => m.model + (m.host ? ' (' + m.host + ')' : '')).join(', ') || null
  return [
    ['Mode', o.mode ? o.mode.charAt(0).toUpperCase() + o.mode.slice(1) : null],
    ['Rounds', typeof o.rounds === 'number' ? plural(o.rounds, 'round') + ' run' + (o.best_round ? ', the best is round ' + o.best_round : '') : null],
    ['Best round scores', scores],
    ['Stopped', o.stop],
    ['Active time', minutesText(o.active_seconds)],
    ['Critic time', minutesText(o.critic_seconds)],
    ['First activity', o.first_activity ? when(o.first_activity) : null],
    ['Last activity', o.last_activity ? when(o.last_activity) : null],
    ['Engine', o.engine ? 'Construct ' + o.engine + (o.engine_first ? ', started on ' + o.engine_first : '') : null],
    ['Builder model', byRole('builder')],
    ['Critic model', byRole('critic')]]
}

function ModelUse({ host, row }) {
  const cost = (row.cost || []).map((c, i) => jsxs('div', { children: [c.usd !== null ? jsx('span', { style: { color: 'var(--ui-text-primary)', fontVariantNumeric: 'tabular-nums', marginRight: 6 }, children: usd(c.usd) }) : null,
    jsx('span', { style: { color: 'var(--ui-text-secondary)' }, children: c.label })] }, i))
  const tools = (row.tools || []).map(([name, n]) => jsxs('span', { style: S.chip, children: [name, jsx('span', { style: { marginLeft: 6, color: 'var(--ui-text-tertiary)' }, children: n })] }, name))
  if (row.tools_other) tools.push(jsx('span', { style: S.chip, children: 'other tools ' + row.tools_other }, '_other'))
  if (row.tools_unnamed) tools.push(jsx('span', { style: S.chip, title: 'Tool calls whose tool the host did not record', children: 'name not recorded ' + row.tools_unnamed }, '_unnamed'))
  return jsxs('div', { style: { padding: '10px 0', borderTop: '1px solid var(--ui-stroke-secondary)' }, children: [
    jsxs('div', { style: { display: 'flex', alignItems: 'baseline', gap: 10, marginBottom: 8, flexWrap: 'wrap' }, children: [
      jsx('div', { style: { fontSize: 13, fontWeight: 600, color: 'var(--ui-text-primary)' }, children: row.model || 'Model not recorded' }),
      jsx('div', { style: { fontSize: 12, color: 'var(--ui-text-secondary)' }, children: ROLE(row.role) }),
      jsx('div', { style: S.grow }),
      jsx('div', { style: { fontSize: 11.5, color: 'var(--ui-text-tertiary)' }, children: plural(row.sessions, 'session') })] }),
    jsx('div', { style: Object.assign({}, LABEL, { fontSize: 10, margin: '2px 0 6px' }), children: 'Tokens' }),
    jsx('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(110px, 1fr))', gap: '10px 14px' }, children: [
      jsx(Stat, { label: 'New input', value: count(row.new), title: 'Input tokens not read from the cache' }, 'n'),
      jsx(Stat, { label: 'Cached input', value: count(row.cached), title: 'Input tokens read from the cache' }, 'c'),
      jsx(Stat, { label: 'Output', value: count(row.output), title: 'Output tokens' }, 'o'),
      jsx(Stat, { label: 'Reasoning', value: count(row.reasoning), title: 'Reasoning tokens' }, 'r'),
      jsx(Stat, { label: 'Cache writes', value: count(row.cache_write), title: 'Input tokens written to the cache' }, 'w'),
      jsx(Stat, { label: 'Cache hits', value: typeof row.cache_hit === 'number' ? Math.round(row.cache_hit * 100) + '%' : null,
        title: 'Cached input tokens as a share of all input tokens' }, 'h')] }),
    jsx('div', { style: Object.assign({}, LABEL, { fontSize: 10, margin: '12px 0 6px' }), children: 'Calls' }),
    jsx('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(110px, 1fr))', gap: '10px 14px' }, children: [
      jsx(Stat, { label: 'API calls', value: count(row.api_calls), title: row.api_calls_missing ? row.api_calls_missing + ' session(s) without a count' : 'Model calls the host counted' }, 'a'),
      jsx(Stat, { label: 'Tool calls', value: count(row.tool_calls) }, 't'),
      host === 'hermes' ? jsx(Stat, { label: 'Subagents', value: count(row.subagents), title: 'Sessions this one started (Hermes records the parent)' }, 's') : null] }),
    tools.length ? jsx('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 10 }, children: tools }) : null,
    jsxs('div', { style: { display: 'grid', gridTemplateColumns: 'minmax(110px, max-content) 1fr', gap: '4px 16px', marginTop: 10, fontSize: 12.5 }, children: [
      jsx('div', { style: { color: 'var(--ui-text-tertiary)' }, children: 'Cost' }), jsx('div', { children: cost })] })] })
}

function HostUse({ block }) {
  const aside = [block.share !== null && block.share !== undefined ? Math.round(block.share * 100) + '% of the tokens' : null, plural(block.sessions, 'session')].filter(Boolean)
  return jsx(Section, { title: block.name, aside: aside.join(', '), children: jsxs('div', { children: [
    block.rows.length ? null : jsx('div', { style: S.text, children: 'No sessions of this project in ' + block.name + '\'s records (a build from before they were kept, or one run elsewhere).' }),
    ...block.rows.map((r, i) => jsx(ModelUse, { host: block.host, row: r }, i)),
    block.host === 'hermes' && block.rows.length ? jsx('div', { style: Object.assign({}, S.text, { marginTop: 8 }), children:
      'Subagent sessions: ' + (block.subagents || 0) + '. Recorded as critic: ' + (block.critic_subagents || 0) + '.' }) : null,
    ...(block.cost_lines || []).map((l, i) => jsx('div', { style: Object.assign({}, S.text, { marginTop: 6 }), children: l }, 'c' + i))] }) })
}

// usage reading is off for a host: what it would read, and the user's own yes behind a plain question
function TurnOn({ off, onDone }) {
  const [asking, setAsking] = useState(null)
  const [busy, setBusy] = useState('')       // what is happening now, shown at once: turning on, then reading
  const [error, setError] = useState('')
  const once = useRef(false)                 // one turn-on, however many clicks arrive
  const ask = useRef(null)
  useEffect(() => {   // the question opens below the fold of a long panel: brought into view
    if (asking && ask.current && typeof ask.current.scrollIntoView === 'function') ask.current.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [asking])
  const allow = async (host, name) => {
    if (once.current) return
    once.current = true
    setError('')
    setBusy('Turning on usage reading for ' + name + '…')
    try {
      const out = await runCommand(null, 'construct usage on ' + host)
      if (!/may now read/.test(out)) throw new Error(out.slice(0, 200))
      setBusy('Reading ' + name + '\'s records for this project: a large history takes a few seconds…')
      onDone()   // the panel reads again; this stays until the numbers replace it
    } catch (err) { setError(errorText(err)); setBusy(''); once.current = false }
  }
  return jsxs('div', { children: [
    ...off.map(o => jsxs('div', { style: { padding: '8px 0', borderTop: '1px solid var(--ui-stroke-secondary)' }, children: [
      jsxs('div', { style: { display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }, children: [
        jsx('div', { style: { fontSize: 13, fontWeight: 600, color: 'var(--ui-text-primary)' }, children: o.name }),
        jsx('div', { style: { fontSize: 12, color: 'var(--ui-text-secondary)' }, children: 'Usage reading is off' }),
        jsx('div', { style: S.grow }),
        asking === o.host ? null : jsx(Button, { label: 'Turn on for ' + o.name, icon: 'unlock', disabled: !!busy, onClick: () => setAsking(o.host) })] }),
      jsx('div', { style: Object.assign({}, S.text, { marginTop: 6 }), children: 'With your yes, Construct reads ' + o.would_read + '.' }),
      asking === o.host ? jsxs('div', { ref: ask, role: 'alertdialog', 'aria-label': 'Allow Construct to read ' + o.name + '\'s usage records',
        style: { marginTop: 10, padding: 12, borderRadius: 8, border: '1px solid var(--ui-accent, var(--ui-stroke-secondary))' }, children: [
          jsx('div', { style: { fontSize: 13, fontWeight: 600, color: 'var(--ui-text-primary)', marginBottom: 6 }, children: 'Allow Construct to read ' + o.name + '\'s usage records?' }),
          jsx('div', { style: Object.assign({}, S.text, { whiteSpace: 'pre-wrap' }), children: o.ask.replace(/\s*Say yes for any of them[\s\S]*$/, '') }),
          jsx('div', { style: Object.assign({}, S.text, { marginTop: 6 }), children: 'This applies to every project, and you can turn it off again with /construct usage off ' + o.host + '.' }),
          busy ? jsxs('div', { role: 'status', 'aria-live': 'polite', style: { display: 'flex', flexDirection: 'column', gap: 6, marginTop: 10 }, children: [
              jsx('div', { style: { fontSize: 12.5, color: 'var(--ui-text-primary)' }, children: busy }), jsx(BusyBar, {})] })
            : jsxs('div', { style: { display: 'flex', gap: 8, marginTop: 10 }, children: [
              jsx(Button, { label: 'Allow', icon: 'check', active: true, onClick: () => allow(o.host, o.name) }),
              jsx(Button, { label: 'Not now', icon: 'close', onClick: () => setAsking(null) })] }),
          error ? jsx('div', { style: Object.assign({}, S.meta, { marginTop: 6, whiteSpace: 'normal' }), children: error }) : null] }) : null] }, o.host))] })
}

function MadeView({ m, onReload, onBoard }) {
  const u = m.usage || { hosts: [], off: [] }
  // what was recorded, row by row; what was not, named once in a line of its own, with why when it is known
  const rows = ownRows(m.own).concat(m.budget ? [['Budget', m.budget.replace(/^Budget: /, '').replace(/\.$/, '')]] : [])
  const kept = rows.filter(r => r[1] !== null && r[1] !== undefined && r[1] !== '')
  const missing = rows.filter(r => !kept.includes(r)).map(r => r[0] === 'Stopped' ? 'why it stopped' : r[0].toLowerCase())
  const gaps = (m.own && m.own.gaps) || []
  return jsxs('div', { children: [
    jsx(Section, { first: true, title: m.world ? 'How this world was made' : 'How it was made', aside: 'Construct\'s own record',
      children: jsxs('div', { children: [
        kept.length ? jsx(Pairs, { rows: kept.concat(missing.length ? [['Not recorded', missing.join(', ')]] : []) }) : null,
        gaps.length ? jsxs('div', { style: { marginTop: kept.length ? 12 : 0, paddingTop: kept.length ? 10 : 0, borderTop: kept.length ? '1px solid var(--ui-stroke-secondary)' : 0 }, children: [
          kept.length ? null : jsx('div', { style: { fontSize: 13, color: 'var(--ui-text-primary)', marginBottom: 6 }, children: 'Construct kept almost no record of how this was made.' }),
          ...gaps.map((g, i) => jsx('div', { style: Object.assign({}, S.text, { marginTop: 4 }), children: g }, i))] }) : null,
        onBoard ? jsxs('div', { style: { display: 'flex', alignItems: 'center', gap: 10, marginTop: 12 }, children: [
          jsx('div', { style: S.text, children: 'What it stands on, source by source:' }),
          jsx(Button, { label: 'Evidence board', icon: 'checklist', onClick: onBoard })] }) : null] }) }),
    m.world && m.members.length ? jsx(Section, { title: 'Its constructs', aside: plural(m.members.length, 'construct'), children: jsx('table', {
      style: { borderCollapse: 'collapse', fontSize: 12.5, width: '100%' }, children: [
        jsx('thead', { children: jsx('tr', { children: ['Construct', 'Mode', 'Rounds', 'Active', 'Engine'].map((h, i) => jsx('th', { style: Object.assign({}, LABEL, { textAlign: i ? 'right' : 'left', padding: '0 0 6px 12px', paddingLeft: i ? 12 : 0 }), children: h }, h)) }) }, 'h'),
        jsx('tbody', { children: m.members.map(x => jsx('tr', { children: [x.title, x.mode, x.rounds, minutesText(x.active_seconds), x.engine].map((v, i) => jsx('td', {
          style: { padding: '5px 0 5px 12px', paddingLeft: i ? 12 : 0, textAlign: i ? 'right' : 'left', borderTop: '1px solid var(--ui-stroke-secondary)', fontVariantNumeric: 'tabular-nums',
            color: v === null || v === undefined ? 'var(--ui-text-tertiary)' : 'var(--ui-text-primary)', fontStyle: v === null || v === undefined ? 'italic' : 'normal' },
          children: v === null || v === undefined ? NOT_RECORDED : String(v) }, i)) }, x.project)) }, 'b')] }) }) : null,
    ...u.hosts.map(b => jsx(HostUse, { block: b }, b.host)),
    u.off.length ? jsx(Section, { title: u.hosts.length ? 'Not read' : 'Usage', aside: 'only with your yes, host by host', children: jsxs('div', { children: [
      jsx('div', { style: Object.assign({}, S.text, { marginBottom: 8 }), children: u.reads }),
      jsx(TurnOn, { off: u.off, onDone: onReload })] }) }) : null] })
}

function MetricsPanel({ project, onBoard }) {
  const [m, setM] = useState(null)
  const [error, setError] = useState('')
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let live = true
    rest('/made?' + query({ project })).then(r => live && setM(r), err => live && setError(errorText(err)))
    return () => { live = false }
  }, [project, tick])
  return jsx('div', { style: { borderBottom: '1px solid var(--ui-stroke-secondary)' }, children:
    error ? jsx('div', { style: Object.assign({}, S.meta, { padding: '10px 16px' }), children: error })
      : !m ? jsx('div', { style: Object.assign({}, S.meta, { padding: '10px 16px' }), children: 'Reading the records…' })
      : jsx(MadeView, { m, onBoard, onReload: () => setTick(t => t + 1) }) })
}

const METRIC_COLS = [['title', 'Construct'], ['rounds', 'Rounds'], ['active_seconds', 'Active'], ['critic_seconds', 'Critic'],
  ['new', 'New input tokens'], ['cached', 'Cached input tokens'], ['output', 'Output tokens'], ['tool_calls', 'Tool calls']]

function tokens(n) {
  n = Number(n) || 0
  return n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? Math.round(n / 1e3) + 'k' : String(n)
}

// Every project's numbers, sortable by any column (a world's row adds its constructs'); opened from the Constructs
// page's folded Metrics button only.
function MetricsTable({ onOpen }) {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const [sort, setSort] = useState({ key: 'active_seconds', down: true })
  useEffect(() => {
    let live = true
    rest('/metrics-table').then(r => live && setRows(Array.isArray(r && r.rows) ? r.rows.filter(x => SLUG.test(String(x.project))) : []),
      err => live && setError(errorText(err)))
    return () => { live = false }
  }, [])
  if (error) return jsx('div', { style: S.meta, children: error })
  if (!rows) return jsx('div', { style: S.meta, children: 'Reading the numbers…' })
  const val = (r, k) => k === 'title' ? String(r.title || '').toLowerCase() : Number(r[k]) || 0
  const sorted = rows.slice().sort((a, b) => { const x = val(a, sort.key), y = val(b, sort.key); return (x < y ? -1 : x > y ? 1 : 0) * (sort.down ? -1 : 1) })
  const cell = (text, right, title) => jsx('td', { title, style: { padding: '4px 10px 4px 0', borderTop: '1px solid var(--ui-stroke-secondary)', textAlign: right ? 'right' : 'left',
    whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums' }, children: text })
  const mins = s => { const m = Math.round((Number(s) || 0) / 60); return m >= 60 ? Math.floor(m / 60) + 'h ' + String(m % 60).padStart(2, '0') + 'm' : m + 'm' }
  return jsxs('div', { style: { overflowX: 'auto' }, children: [
    jsx('table', { style: { borderCollapse: 'collapse', fontSize: 12, color: 'var(--ui-text-secondary)', width: '100%' }, children: [
      jsx('thead', { children: jsx('tr', { children: METRIC_COLS.map(([k, label]) => jsx('th', {
        onClick: () => setSort(s => ({ key: k, down: s.key === k ? !s.down : k !== 'title' })),
        style: { textAlign: k === 'title' ? 'left' : 'right', padding: '0 10px 4px 0', fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap',
          color: sort.key === k ? 'var(--ui-text-primary)' : 'var(--ui-text-tertiary)' },
        children: label + (sort.key === k ? (sort.down ? ' ↓' : ' ↑') : '') }, k)) }) }, 'h'),
      jsx('tbody', { children: sorted.map(r => jsx('tr', { children: [
        jsx('td', { style: { padding: '4px 10px 4px 0', borderTop: '1px solid var(--ui-stroke-secondary)' }, children: jsx('span', {
          style: { cursor: 'pointer', color: 'var(--ui-text-primary)' }, onClick: () => onOpen && onOpen(r.project),
          children: r.title + (r.world && r.constructs ? ' (with ' + plural(r.constructs, 'construct') + ')' : '') }) }),
        cell(r.rounds || '—', true), cell(mins(r.active_seconds), true), cell(mins(r.critic_seconds), true),
        cell(r.sessions ? tokens(r.new) : '—', true), cell(r.sessions ? tokens(r.cached) : '—', true), cell(r.sessions ? tokens(r.output) : '—', true),
        cell(r.sessions ? String(r.tool_calls || 0) : '—', true)] }, r.project)) }, 'b')] }),
    jsx('div', { style: Object.assign({}, S.meta, { marginTop: 6, whiteSpace: 'normal' }),
      children: 'Tokens and tool calls come from this machine\'s own host records, usage numbers only, for the hosts you agreed to (you turn a host on or off with /construct usage on|off <host>).' })] })
}

// ---------------------------------------------------------------------------- a page in a frame (constructs, kits)

// Shows one page: the loader in a sandboxed frame, the page posted to it once both are there. `route` is the backend
// route that answers {html, loader, card}; `kind` is what the loader checks it as (construct, assembly, booklet).
// a world's page reports what was moved by hand: only well-formed changes pass, to be saved by /construct arrange
const PLACE_ID = /^[a-z0-9][a-z0-9_.-]{0,63}$/
const MEMBER = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/   // a world overview's member page: members/<its folder>/
const FINISH_PART = /^[A-Za-z0-9_.*?\[\]-]{1,120}$/   // a part's id or a pattern of ids, as a material map names them
const HEXCOL = /^#[0-9a-fA-F]{6}$/
const FINISH_NAMES = ['paint', 'brushed', 'chrome', 'wood', 'rubber', 'plastic', 'glass', 'light']
function arrangeChanges(list) {
  if (!Array.isArray(list)) return []
  const fin = v => typeof v === 'number' && isFinite(v) && Math.abs(v) < 1e6
  return list.slice(0, 256).filter(c => c && typeof c === 'object' && PLACE_ID.test(String(c.id)) &&
    Array.isArray(c.move) && c.move.length === 3 && c.move.every(fin) && fin(c.turn) &&
    Array.isArray(c.pivot) && c.pivot.length === 2 && c.pivot.every(fin))
    .map(c => ({ id: c.id, move: c.move.slice(), turn: c.turn, pivot: c.pivot.slice() }))
}

// the library a world draws on: your constructs, the shipped ones, the gallery's (fetched once, by name), by kind
const KINDS = ['Vehicles', 'Buildings', 'Machines and instruments', 'Objects', 'Living things']
const CATEGORY_KIND = { vehicle: 'Vehicles', architecture: 'Buildings', machine: 'Machines and instruments',
  organism: 'Living things' }
// rows keep their full height (a picture and a title) and the box scrolls: a fixed-height grid would squeeze the
// pictures out of a long list
const MINI = { display: 'grid', gap: 8, gridTemplateColumns: 'repeat(auto-fill, minmax(132px, 1fr))', gridAutoRows: 'max-content',
  maxHeight: 300, overflowY: 'auto', overscrollBehavior: 'contain', alignContent: 'start' }

function MiniTile({ title, sub, load, deps, onPick }) {
  return jsxs('button', {
    type: 'button', onClick: onPick, title,
    style: { display: 'flex', flexDirection: 'column', padding: 0, borderRadius: 8, overflow: 'hidden', cursor: 'pointer', textAlign: 'left',
      border: '1px solid var(--ui-stroke-secondary)', background: 'transparent', minWidth: 0 },
    children: [jsx(Img, { load, deps }),
      jsxs('div', { style: { padding: '5px 7px', minWidth: 0 }, children: [
        jsx('div', { style: Object.assign({}, S.title, { fontSize: 12 }), children: title }),
        sub ? jsx('div', { style: Object.assign({}, S.meta, { fontSize: 10 }), children: sub }) : null] })]
  })
}

function Picker({ onPick, exclude }) {
  const [rows, setRows] = useState(null)
  const [q, setQ] = useState('')
  const [kind, setKind] = useState('All')
  useEffect(() => {
    let live = true
    Promise.all([rest('/projects').catch(() => ({})), rest('/examples').catch(() => ({})), rest('/gallery').catch(() => ({}))]).then(([p, e, g]) => {
      if (!live) return
      const mine = (Array.isArray(p.projects) ? p.projects : []).filter(r => !r.world && r.newest && r.project !== exclude)
        .map(r => ({ name: r.project, title: r.title, from: 'Yours', kind: KINDS.includes(r.group) ? r.group : 'Objects',
          load: r.newest.has_thumb ? () => rest('/thumb?' + query({ project: r.project, build: r.newest.build })) : null }))
      const shipped = (Array.isArray(e.examples) ? e.examples : []).map(r => ({ name: r.name, title: r.title, from: 'Shipped',
        kind: KINDS.includes(r.group) ? r.group : CATEGORY_KIND[r.category] || 'Objects', load: r.has_thumb ? () => rest('/example-thumb?' + query({ name: r.name })) : null }))
      const seen = new Set(shipped.map(r => r.name))
      const more = (Array.isArray(g.constructs) ? g.constructs : []).filter(r => !seen.has(r.name))
        .map(r => ({ name: r.name, title: r.title, from: 'Gallery', kind: 'Objects', load: null }))
      setRows([...shipped, ...mine, ...more].filter(r => SLUG.test(String(r.name))))
    })
    return () => {
      live = false
    }
  }, [exclude])
  const needle = q.trim().toLowerCase()
  const shown = (rows || []).filter(r => (kind === 'All' || r.kind === kind || r.from === kind) &&
    (!needle || (r.title + ' ' + r.name).toLowerCase().includes(needle)))
  const kinds = ['All'].concat(KINDS.filter(k => (rows || []).some(r => r.kind === k)), ['Yours', 'Gallery'].filter(k => (rows || []).some(r => r.from === k)))
  return jsxs('div', {
    style: Object.assign({}, S.bar, { flexDirection: 'column', alignItems: 'stretch', gap: 8 }),
    children: [
      jsxs('div', { style: { display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }, children: [
        jsx('input', { value: q, placeholder: 'Find: FJ62, chair, lamp…', onChange: e => setQ(e.target.value), autoFocus: true,
          style: { font: 'inherit', fontSize: 12, padding: '4px 8px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)',
            background: 'transparent', color: 'var(--ui-text-primary)', width: 180 } }),
        ...kinds.map(k => jsx(Button, { label: k, active: kind === k, onClick: () => setKind(k) }, k))] }),
      !rows ? jsx('div', { style: S.meta, children: 'Loading the library…' }) : jsx('div', {
        style: MINI,
        children: shown.slice(0, 120).map(r => jsx(MiniTile, { title: r.title, sub: r.from, load: r.load, deps: [r.from + r.name],
          onPick: () => onPick(r.name) }, r.from + r.name))
      })
    ]
  })
}

// one of the user's worlds to drop a construct into
function WorldChooser({ onPick }) {
  const [rows, setRows] = useState(null)
  useEffect(() => {
    let live = true
    rest('/projects').then(r => live && setRows((Array.isArray(r && r.projects) ? r.projects : []).filter(p => p.world && SLUG.test(String(p.project)))),
      () => live && setRows([]))
    return () => {
      live = false
    }
  }, [])
  return jsxs('div', {
    style: Object.assign({}, S.bar, { flexDirection: 'column', alignItems: 'stretch', gap: 8 }),
    children: [
      jsx('div', { style: S.meta, children: 'Drop it into which world? It lands in the middle, on whatever is there; then drag it where it belongs.' }),
      !rows ? jsx('div', { style: S.meta, children: 'Loading your worlds…' }) : !rows.length
        ? jsx('div', { style: S.meta, children: 'No worlds yet: open one under Worlds (the shipped ones are a click away).' })
        : jsx('div', { style: MINI, children: rows.map(r => jsx(MiniTile, { title: r.title, sub: r.newest && r.newest.placements ? plural(r.newest.placements, 'construct') : 'world',
          load: r.newest && r.newest.has_thumb ? () => rest('/thumb?' + query({ project: r.project, build: r.newest.build })) : null,
          deps: [r.project], onPick: () => onPick(r.project) }, r.project)) })
    ]
  })
}

// runs one of the plugin's own /construct commands in the gateway (no model turn). `sessionId`: the chat a card was
// shown in, for an action started inside that chat. Without one (every action on the Constructs and Worlds pages) the
// command runs in the page's own quiet session, never in a chat that happens to be in front: a page action must not
// wake a chat the user stopped or left.
async function runCommand(sessionId, command) {
  const host = sdk.host
  const sid = typeof sessionId === 'string' && sessionId ? sessionId : null
  if (!host || typeof host.request !== 'function') throw new Error('the Hermes host is not available')
  if (sid) {
    const res = await host.request('slash.exec', { session_id: sid, command })
    return String((res && res.output) || '')
  }
  // No chat open (the Constructs page on its own): a plugin command needs a live session but no model turn,
  // so the page keeps one quiet session of its own per profile and reuses it.
  for (let attempt = 0; attempt < 2; attempt++) {
    const id = await pageSession(host, attempt > 0)
    try {
      const res = await host.request('slash.exec', { session_id: id, command })
      return String((res && res.output) || '')
    } catch (err) {
      if (attempt > 0 || !/session not found|4001/i.test(String((err && err.message) || err))) throw err
    }
  }
  return ''
}

const PAGE_SESSIONS = {}
async function pageSession(host, fresh) {
  let profile = ''
  try { profile = (host.state && host.state.profile && host.state.profile.get()) || '' } catch { profile = '' }
  if (!fresh && PAGE_SESSIONS[profile]) return PAGE_SESSIONS[profile]
  const made = await host.request('session.create', profile ? { profile, title: 'Construct page' } : { title: 'Construct page' })
  const id = made && made.session_id
  if (!id) throw new Error('could not open a session for the change')
  PAGE_SESSIONS[profile] = id
  return id
}

// ---------------------------------------------------------------------------- Open, for what ships with the plugin

// Open (Open yours, Another copy) on the Constructs and Worlds pages, with no chat and no model: the gateway makes the
// shipped construct or world the user's own and starts its build in the background (/construct open-example,
// /construct open-world), which answers in a second or two; the page then follows that build until its page is there.
// The host gives up on a command after 30 s (a busy computer, or a command queued behind another), while the gateway
// goes on with it; so a long build never rides on one command: its state is read from the backend (/job, a file read),
// and a command that ran out of time is asked again, without `new`, which returns the copy the first one made.
const OPEN_VERB = { world: 'open-world', construct: 'open-example' }
const OPEN_ASKS = 6               // a command that keeps running out of time is asked this often, then it is an error
const OPEN_AGAIN_MS = 5000
const OPEN_POLL_MS = 2000
const OPEN_LONG_S = 2 * 3600      // a build still running after this is left to finish on its own (it appears when done)
const OPEN_PUBLISH_S = 120        // an ended build whose page is not there after this, with the gateway asked, is an error
const TIMED_OUT = /timed out|timeout/i
const clock = { now: () => Date.now() }

// an Open's own error, in the gateway's or the build's words: shown as it is (errorText would read a build's "not found"
// as the backend missing)
function said(text) {
  const err = new Error(text)
  err.said = true
  return err
}

function openError(err) {
  return err && err.said ? String(err.message).slice(0, 600) : errorText(err)
}

function duration(s) {
  s = Math.max(0, Math.round(s || 0))
  return s < 60 ? s + ' s' : Math.floor(s / 60) + ' min' + (s % 60 ? ' ' + (s % 60) + ' s' : '')
}

// The gateway's answer to an Open: yours already (shown), or a project and the build it follows. Any other answer is
// the gateway's own error, said as it is.
function openAnswer(out) {
  const yours = /^Yours already: (\S+)/.exec(out)
  if (yours) return { project: yours[1] }
  const m = /^(?:Building yours: (\S+)|Opened \S+ as (\S+)\. Building) \(build (\d{8}-\d{6}-[0-9a-f]{4}), job ([0-9a-f]{12})\)/.exec(out)
  if (!m) throw said(String(out || '').trim().slice(0, 300) || 'it could not be opened (the gateway gave no answer)')
  return { project: m[1] || m[2], build: m[3], job: m[4], copied: !m[1] }
}

async function askOpen(kind, name, again, onNote) {
  let command = 'construct ' + OPEN_VERB[kind] + ' ' + name + (again ? ' new' : '')
  let last = null
  for (let ask = 1; ask <= OPEN_ASKS; ask++) {
    try {
      return openAnswer(await runCommand(null, command))
    } catch (err) {
      if (err && err.said || !TIMED_OUT.test(String((err && err.message) || err))) throw err   // the gateway's own answer stands
      last = err
      if (ask === OPEN_ASKS) break
      // the gateway may still be making it: asked again, Open finds the copy it made rather than making another
      command = 'construct ' + OPEN_VERB[kind] + ' ' + name
      onNote('Hermes did not answer in time (' + errorText(err) + '); it may still be making it: asking again (' + (ask + 1) + ' of ' + OPEN_ASKS + ')…')
      await sleep(OPEN_AGAIN_MS)
    }
  }
  throw said('Hermes did not answer, ' + OPEN_ASKS + ' times (' + errorText(last) + '). Try Open again when the computer is less busy: a copy it made meanwhile opens then.')
}

// A build's error as the user can act on it: the last lines its log or its result wrote, not the whole log.
function buildError(text) {
  const lines = String(text || '').replace(/^Job [0-9a-f]+ failed:?\s*/, '').split('\n').map(l => l.trim()).filter(Boolean)
  const tail = lines.filter(l => !/^the build failed:?$/i.test(l)).slice(-4).join(' ')
  return 'Its build failed: ' + (tail.slice(-500) || 'the build stopped without saying why')
}

// Follow an Open's build until its page is there. `o`: {project, build, job}; `size`: what the note says it takes.
// Returns true when the page is there, false when the build is still running after OPEN_LONG_S (it appears on its
// page when done); throws the build's own error.
async function followOpen(o, onNote, size) {
  const t0 = clock.now()
  let misses = 0            // /job answers missed in a row: after three the gateway is asked instead (an older backend)
  let ended = 0             // when the build was first seen ended
  let asked = 0             // when the gateway was last asked about the job (its answer publishes an ended build)
  let answer = ''
  const ask = async () => {   // the gateway's word; a slow answer (a publish past the host's 30 s) is waited out
    asked = clock.now()
    try { answer = await runCommand(null, 'construct job ' + o.job) } catch { answer = '' }
    return answer
  }
  for (;;) {
    try {
      if (await rest('/card?' + query({ project: o.project, build: o.build }))) return true
    } catch { /* not there yet */ }
    let job = null
    if (misses < 3) {
      try { job = await rest('/job?' + query({ id: o.job })); misses = 0 } catch { misses++ }
    }
    if (!job && misses < 3) { await sleep(OPEN_POLL_MS); continue }
    const now = clock.now()
    const took = job && typeof job.elapsed_s === 'number' ? job.elapsed_s : (now - t0) / 1000
    let state = job ? job.state : ''
    if (!job) {   // no /job: the gateway says, every poll
      await ask()
      state = / failed/.test(answer) ? 'failed' : / is running/.test(answer) || !answer ? 'running' : 'ended'
    } else if (state === 'running' && now - asked > 60000) {   // now and then: a child that died fails there
      if (/ failed/.test(await ask())) state = 'failed'
    }
    if (state === 'failed' || state === 'stopped') throw said(buildError((job && job.error) || answer))
    if (state === 'running') {
      onNote('Building it: ' + duration(took) + ' so far. ' + size + ' It opens here when it is built.')
      if (took > OPEN_LONG_S) return false
    } else {   // ended: published by the gateway's answer, then its card is looked for
      ended = ended || now
      onNote('Built' + (took ? ' in ' + duration(took) : '') + ': putting it on the page…')
      if (job && now - asked > 15000 && / failed/.test(await ask())) throw said(buildError(job.error || answer))
      if (clock.now() - ended > OPEN_PUBLISH_S * 1000) {
        throw said('Its build ended but its page did not appear' + (answer ? ' (' + answer.slice(0, 200) + ')' : '') + '. Try Open again.')
      }
    }
    await sleep(OPEN_POLL_MS)
  }
}

// One Open of a shipped construct or world, start to end: {project, ready} (ready false: still building after hours,
// it appears on its page when done). Throws what went wrong, in the gateway's or the build's own words.
async function openShippedThing(kind, item, again, onNote) {
  const o = await askOpen(kind, item.name, again, onNote)
  if (!o.job) return { project: o.project, ready: true }
  const size = kind === 'world'
    ? 'A world of ' + plural(item.placements || 0, 'construct') + ' takes ' + ((item.placements || 0) > 12 ? 'several minutes, longer on a busy computer.' : 'a minute or two.')
    : 'A construct takes a minute or so, longer on a busy computer.'
  onNote((o.copied ? 'Made "' + item.title + '" yours' : 'Your copy of "' + item.title + '" had no page yet') + ': building it…')
  return { project: o.project, ready: await followOpen(o, onNote, size), build: o.build, job: o.job }
}

function bytesOf(b64) {
  const bin = atob(b64)
  const bytes = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
  return bytes
}

async function gunzipText(b64) {
  const bytes = bytesOf(b64)
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
  const text = await new Response(stream).text()
  if (text.length > PAGE_MAX) throw new Error('too large')
  return text
}

function PageFrame({ route, kind, loaderUrl, height, onCard, onState, control, onOpenSteps, onArrange, onFinish, onOpenMember }) {
  const frameRef = useRef(null)
  const htmlRef = useRef(null)
  const readyRef = useRef(false)
  const [src, setSrc] = useState(loaderUrl || null)
  const srcRef = useRef(src)
  srcRef.current = src
  const [failed, setFailed] = useState('')
  const [shown, setShown] = useState(false)
  const cameraWait = useRef(null)
  const kindRef = useRef(kind)   // what the backend says the page is (a board shown from a chat's build) wins
  const piecesRef = useRef(null)   // {project, build}: the page is a world in pieces, fetched one file at a time

  const post = useCallback(message => {
    const frame = frameRef.current
    if (frame && frame.contentWindow) frame.contentWindow.postMessage(message, '*')
  }, [])

  const deliver = useCallback(() => {
    if (!readyRef.current || !htmlRef.current) return
    post({ type: 'construct:page', html: htmlRef.current, kind: kindRef.current, pieces: !!piecesRef.current })
    setShown(true)
  }, [post])

  useEffect(() => {
    let live = true
    htmlRef.current = null
    piecesRef.current = null
    readyRef.current = false
    setFailed('')
    setShown(false)
    if (!loaderUrl) setSrc(null)
    rest(route, { timeoutMs: 120000 }).then(async view => {
        if (!live) return
        // a large page (a world) travels gzipped; the browser unpacks it
        if (view && typeof view.html_gz === 'string' && view.html_gz.length < PAGE_MAX) {
          try {
            view = Object.assign({}, view, { html: await gunzipText(view.html_gz) })
          } catch {
            setFailed('The page could not be unpacked.')
            return
          }
          if (!live) return
        }
        const html = view && view.html
        if (typeof html !== 'string' || html.length > PAGE_MAX || !/^\s*<!doctype html>/i.test(html.slice(0, 64))) {
          setFailed('The page could not be read.')
          return
        }
        htmlRef.current = html
        kindRef.current = view.kind === 'board' ? 'board' : kind
        const pc = view.pieces
        piecesRef.current = pc && typeof pc === 'object' && SLUG.test(String(pc.project)) && BUILD.test(String(pc.build))
          ? { project: pc.project, build: pc.build } : null
        if (view.card && onCard) onCard(view.kind === 'board' ? Object.assign({}, view.card, { kind: 'board', stale: view.stale === true }) : view.card)
        // the plugin's current loader, also for a card shown before an update (its message keeps the old one)
        const loader = view.loader
        if (typeof loader === 'string' && loader.length <= LOADER_MAX) {
          const next = 'data:text/html;charset=utf-8,' + encodeURIComponent(loader)
          if (next !== srcRef.current) {   // the same loader: the frame stays, and its ready message still counts
            readyRef.current = false
            setSrc(next)
          }
        } else if (!loaderUrl) {
          setFailed('The page could not be read.')
          return
        }
        deliver()
      },
      err => {
        if (!live) return
        const reason = errorText(err)
        setFailed(reason)
        post({ type: 'construct:failed', reason })
      }
    )
    return () => {
      live = false
    }
  }, [route, loaderUrl, deliver, post, onCard, kind])

  useEffect(() => {
    if (loaderUrl && !htmlRef.current) setSrc(loaderUrl)
  }, [loaderUrl])

  useEffect(() => {
    if (!CTX) return undefined
    return CTX.addEventListener(window, 'message', event => {
      const frame = frameRef.current
      if (!frame || event.source !== frame.contentWindow) return
      const d = event.data
      if (!d || typeof d !== 'object' || typeof d.type !== 'string') return
      if (d.type === 'construct:loader-ready') {
        readyRef.current = true
        deliver()
      } else if (d.type === 'construct:piece') {
        // one file of a world in pieces, by its name only; the backend checks it again and finds it in the build
        const pc = piecesRef.current
        const id = d.id
        if (typeof id !== 'number' || !Number.isInteger(id) || id < 1 || id > 1e6) return
        if (!pc || typeof d.file !== 'string' || !PIECE_FILE.test(d.file)) {
          post({ type: 'construct:piece', id, status: 404 })
          return
        }
        rest('/piece?' + query({ project: pc.project, build: pc.build, file: d.file }), { timeoutMs: 120000 }).then(got => {
          if (piecesRef.current !== pc) return   // the card moved on to another page
          const b64 = got && got.file === d.file ? got.data : null
          if (typeof b64 !== 'string' || b64.length > PIECE_MAX * 4 / 3 + 4) {
            post({ type: 'construct:piece', id, status: 502 })
            return
          }
          const bytes = bytesOf(b64)
          const now = frameRef.current
          if (now && now.contentWindow) now.contentWindow.postMessage({ type: 'construct:piece', id, bytes: bytes.buffer }, '*', [bytes.buffer])
        }, err => {
          if (piecesRef.current === pc) post({ type: 'construct:piece', id, status: /413|too large/i.test(String((err && err.message) || err)) ? 413 : 404 })
        })
      } else if (d.type === 'construct:state' && onState) {
        onState({ ready: d.ready === true, mode: d.mode === 'provenance' ? 'provenance' : 'light', solid: d.solid === true,
          hasSolid: d.hasSolid === true, step: typeof d.step === 'number' && d.step >= 0 && d.step < 1000 ? d.step : 0,
          world: d.world === true, arranging: d.arranging === true, canArrange: d.canArrange === true, canAct: d.canAct === true,
          canFinish: d.canFinish === true, finishing: d.finishing === true,
          hasReading: d.hasReading === true,
          views: Array.isArray(d.views) ? d.views.filter(v => v && typeof v.id === 'string' && v.id.length < 80).slice(0, 300)
            .map(v => ({ id: v.id, label: String(v.label || v.id).slice(0, 80) })) : null,
          periods: Array.isArray(d.periods) ? d.periods.filter(p => p && MEMBER.test(String(p.id))).slice(0, 12)
            .map(p => ({ id: p.id, label: String(p.label || p.id).slice(0, 60), date: typeof p.date === 'string' ? p.date.slice(0, 40) : '' })) : null,
          period: typeof d.period === 'string' && MEMBER.test(d.period) ? d.period : null })
      } else if (d.type === 'construct:arranged' && onArrange) {
        onArrange({ on: d.on === true, selected: typeof d.selected === 'string' ? d.selected.slice(0, 64) : null,
          changes: arrangeChanges(d.changes), hits: Array.isArray(d.hits) ? d.hits.slice(0, 4).map(h => String(h).slice(0, 80)) : [],
          several: typeof d.several === 'number' ? d.several : 0, snap: d.snap === true, canUndo: d.canUndo === true, canRedo: d.canRedo === true })
      } else if (d.type === 'construct:finish-pick' && onFinish) {
        const p = d.pick
        const id = v => (typeof v === 'string' && FINISH_PART.test(v) ? v : null)
        onFinish(p && id(p.part) ? { placement: p.placement && PLACE_ID.test(String(p.placement)) ? p.placement : null, part: p.part,
          shared: Array.isArray(p.shared) ? p.shared.filter(x => PLACE_ID.test(String(x))).slice(0, 50) : [],
          title: typeof p.title === 'string' ? p.title.slice(0, 120) : null,
          material: typeof p.material === 'string' && p.material.length <= 120 ? p.material : null,
          together: Math.max(0, Math.min(10000, +p.together || 0)),
          pattern: id(p.pattern), label: String(p.label || p.part).slice(0, 120), siblings: Math.max(0, Math.min(10000, +p.siblings || 0)),
          color: typeof p.color === 'string' && HEXCOL.test(p.color) ? p.color.toLowerCase() : null,
          finish: FINISH_NAMES.includes(p.finish) ? p.finish : null } : null)
      } else if (d.type === 'construct:camera' && cameraWait.current) {
        const c = d.camera
        const ok = c && Array.isArray(c.target) && c.target.length === 3 && c.target.every(v => typeof v === 'number' && isFinite(v))
        cameraWait.current(ok ? { target: c.target, yaw: +c.yaw || 0, pitch: +c.pitch || 0, dist: +c.dist || 10, focus: +c.focus || undefined,
          mode: c.mode === 'provenance' ? 'provenance' : 'light', solid: c.solid === true } : null)
        cameraWait.current = null
      } else if (d.type === 'construct:open-steps' && onOpenSteps) {
        onOpenSteps(typeof d.step === 'number' && d.step >= 1 && d.step < 1000 ? Math.floor(d.step) : 1)
      } else if (d.type === 'construct:open-member' && onOpenMember && typeof d.member === 'string' && MEMBER.test(d.member)) {
        onOpenMember({ name: d.member, label: String(d.label || d.member).slice(0, 120) })
      } else if (d.type === 'construct:link' && typeof d.url === 'string' && /^https?:\/\/[^\s"<>]+$/i.test(d.url) && d.url.length < 2000) {
        // a source cited on an evidence board: in the browser, never in the frame
        if (CTX && CTX.os && typeof CTX.os.openExternal === 'function') CTX.os.openExternal(d.url)
      }
    })
  }, [deliver, onState, onOpenSteps, onArrange, onFinish, onOpenMember])

  useEffect(() => {
    if (control) {
      control.current = {
        key: key => typeof key === 'string' && KEYS.has(key) && post({ type: 'construct:key', key }),
        step: n => typeof n === 'number' && n >= 1 && n < 1000 && post({ type: 'construct:step', step: Math.floor(n) }),
        arrange: (action, value) => ['on', 'off', 'reset', 'turn', 'lift', 'put-back', 'undo', 'redo', 'snap'].includes(action) && post({ type: 'construct:arrange', action, value }),
        camera: () => new Promise(resolve => {
          cameraWait.current = resolve
          post({ type: 'construct:camera' })
          setTimeout(() => { if (cameraWait.current === resolve) { cameraWait.current = null; resolve(null) } }, 3000)
        }),
        select: id => PLACE_ID.test(String(id)) && post({ type: 'construct:arrange', action: 'select', id }),
        finish: (action, parts, color, material) => ['on', 'off', 'clear'].includes(action) ? post({ type: 'construct:finish', action })
          : action === 'preview' && Array.isArray(parts) && parts.every(x => FINISH_PART.test(x)) && HEXCOL.test(color) &&
            post({ type: 'construct:finish', action, parts, color, material: typeof material === 'string' ? material.slice(0, 120) : null }),
        action: name => ['solid', 'provenance', 'replay', 'skip', 'home', 'keys'].includes(name) && post({ type: 'construct:action', name }),
        view: id => typeof id === 'string' && id.length < 80 && post({ type: 'construct:view', id }),
        period: id => typeof id === 'string' && MEMBER.test(id) && post({ type: 'construct:period', id })
      }
    }
  }, [control, post])

  return jsxs('div', {
    style: Object.assign({}, S.frameBox, { height }),
    children: [
      src && typeof sdk.SandboxedFrame === 'function'
        ? jsx(sdk.SandboxedFrame, { ref: frameRef, src, title: 'Construct', sandbox: 'allow-scripts allow-pointer-lock', style: S.frame }, src.length)
        : null,
      failed || !shown ? jsx('div', { style: S.wait, children: failed || 'Opening…' }) : null
    ]
  })
}

// ---------------------------------------------------------------------------- the live construct

// Follows a NetLogo run's previews: while its job runs, each newer drawing of the run replaces the shown build.
function useRunPreview(project, jobId) {
  const [latest, setLatest] = useState(null)
  useEffect(() => {
    if (!CTX || !jobId) return undefined
    return CTX.onEvent('plugin.construct.run.preview', ev => {
      const p = ev && ev.payload
      if (!p || p.project !== project || p.job_id !== jobId || !BUILD.test(String(p.build || ''))) return
      setLatest({ build: p.build, ticks: num(p.ticks), final: p.final === true })
    })
  }, [project, jobId])
  return latest
}

// The toolbar and title around a live construct; `sessionId` enables the actions that ask the agent.
function ConstructCard({ project, build, loaderUrl, title, parts, sessionId, height, extra, jobId, drop, period, onPeriod, whole, onExit }) {
  const control = useRef(null)
  const [card, setCard] = useState(null)
  const [view, setView] = useState({ ready: false, mode: 'light', solid: false, hasSolid: false })
  const busy = useBusy(sessionId)
  const run = useRunPreview(project, jobId)
  const [arr, setArr] = useState({ on: false, selected: null, changes: [], hits: [], several: 0, snap: false, canUndo: false, canRedo: false })
  const [naming, setNaming] = useState(false)          // saving the camera as a named view: the name being typed
  const [viewName, setViewName] = useState('')
  const [made, setMade] = useState(null)               // a file the card just made (an export, a picture): {path, label}
  // a build being made from a saved arrangement or a drop-in: {build, job, ready}
  const [follow, setFollow] = useState(drop && drop.job ? { build: null, job: drop.job, ready: false } : null)
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [picking, setPicking] = useState(false)
  const [selectNext, setSelectNext] = useState(drop && drop.select ? drop.select : null)   // a construct just placed: chosen once its build is shown
  const [full, setFull] = useState(false)               // grown in place in the chat (a Hermes without workspace tabs)
  const [rootRef, rootHeight] = useOwnHeight(!!whole)   // whole: the card is a workspace tab of its own
  const [metricsOpen, setMetricsOpen] = useState(false)   // How it was made, under the title (closed by default)
  const [choosing, setChoosing] = useState(false)       // a construct's card: choosing the world to drop it into
  // Finish: colours chosen by hand in the solid view; the part clicked, the colour and finish chosen, this part or its kind
  const [fin, setFin] = useState({ on: false, pick: null, color: '#888888', finish: 'paint', scope: 'one' })
  useEffect(() => {
    if (!full || !CTX) return undefined
    return CTX.addEventListener(window, 'keydown', e => { if (e.key === 'Escape') setFull(false) })
  }, [full])
  // the round menu: the card opens the project's newest build; earlier rounds' builds are one choice away
  const [builds, setBuilds] = useState(null)   // the project's builds, newest first
  const [chosen, setChosen] = useState(null)   // a build picked from the menu
  const [member, setMember] = useState(null)   // a world drawn as an overview: one construct shown whole ({name, label})
  useEffect(() => {
    let live = true
    rest('/project?' + query({ project })).then(p => {
      if (live && p && Array.isArray(p.builds)) setBuilds(p.builds.filter(b => b && typeof b.build === 'string' && BUILD_ID.test(b.build)))
    }, () => {})
    return () => { live = false }
  }, [project, follow && follow.ready])
  const latest = builds && builds.length ? builds[0].build : null
  const shownBuild = follow && follow.ready ? follow.build : run ? run.build : (chosen || latest || build)
  useEffect(() => {
    if (!follow || follow.ready) return undefined
    let live = true
    const tick = async () => {
      let target = follow.build
      for (let i = 0; i < 240 && live; i++) {
        try {
          if (!target) throw new Error('no build yet')
          const c = await rest('/card?' + query({ project, build: target }))
          if (c && c.build === follow.build) {
            if (live) {
              setFollow({ build: target, job: follow.job, ready: true })
              setNote(n => (n ? n.replace(/Rebuilding[^.]*\.?\s*$/, 'Rebuilt: this is the new build.') : n))
              setArr({ on: false, selected: null, changes: [] })
              setFin(f => Object.assign({}, f, { on: false, pick: null }))   // the new build shows the saved colours
            }
            return
          }
        } catch {
          /* not published yet: asking after the job publishes it once it has ended */
          try {
            const out = await runCommand(sessionId, 'construct job ' + follow.job)
            const named = /\(build (\d{8}-\d{6}-[0-9a-f]{4})\)/.exec(out)
            if (named) target = named[1]
            if (/ failed/.test(out) && live) {
              setNote(out.slice(0, 300))
              return
            }
          } catch {
            /* the next turn asks again */
          }
        }
        await sleep(2000)
      }
      if (live) setNote('The rebuild is taking long: it appears on the Constructs page when it is done.')
    }
    tick()
    return () => {
      live = false
    }
  }, [follow, project, sessionId])
  const command = async (text, doing) => {
    if (saving) return
    setSaving(true)
    setNote(doing)
    try {
      const out = await runCommand(sessionId, text)
      const m = /\(build (\d{8}-\d{6}-[0-9a-f]{4}), job ([0-9a-f]{12})\)/.exec(out)
      setNote(out.replace(/\s*\(build [^)]*\)/, '').slice(0, 400))
      if (m) setFollow({ build: m[1], job: m[2], ready: false })
      const placed = /^Placed (\S+) in /.exec(out)
      if (placed) setSelectNext(placed[1])
    } catch (err) {
      setNote(errorText(err))
    } finally {
      setSaving(false)
    }
  }
  const periodAsked = useRef(null)
  useEffect(() => {   // a period asked for by the project view (Then, Now, a dated one): shown once the page is ready
    if (period && view.ready && control.current && periodAsked.current !== period) {
      periodAsked.current = period
      control.current.period(period)
    }
  }, [period, view.ready])
  useEffect(() => { if (onPeriod && view.period) onPeriod(view.period) }, [view.period])   // chosen on the page itself too
  useEffect(() => {   // the construct just placed is chosen, ready to drag, once its new build is on the page
    if (selectNext && follow && follow.ready && view.ready && view.canArrange && control.current) {
      control.current.select(selectNext)
      setSelectNext(null)
    }
  }, [selectNext, follow, view])
  const place = async name => {
    setPicking(false)
    if (arr.changes.length) {   // moves not saved yet are saved first: the new construct joins the world as you left it
      setNote('Saving your moves first…')
      try {
        await runCommand(sessionId, 'construct arrange ' + project + ' ' + JSON.stringify(arr.changes))
      } catch (err) {
        setNote(errorText(err))
        return
      }
    }
    command('construct place ' + project + ' ' + name, 'Placing ' + name + ': checking the world and rebuilding it…')
  }
  const finParts = scope => { const pk = fin.pick; return !pk || scope === 'material' ? [] : [scope === 'kind' && pk.pattern ? pk.pattern : pk.part] }
  const finPreview = (color, scope) => {
    const sc = scope === undefined ? fin.scope : scope
    return control.current && fin.pick && HEXCOL.test(color) &&
      control.current.finish('preview', finParts(sc), color, sc === 'material' ? fin.pick.material : null)
  }
  const finToggle = () => {
    if (!control.current) return
    if (fin.on) { control.current.finish('clear'); control.current.finish('off'); setFin(f => Object.assign({}, f, { on: false, pick: null })); return }
    if (arr.on) control.current.arrange('off')
    if (!view.solid) act('solid')
    control.current.finish('on')
    setFin(f => Object.assign({}, f, { on: true, pick: null }))
  }
  const finSave = () => fin.pick && command('construct finish ' + project + ' ' + JSON.stringify(Object.assign(
    fin.pick.placement ? { placement: fin.pick.placement } : {},
    fin.scope === 'material' && fin.pick.material ? { material: fin.pick.material } : { parts: finParts(fin.scope) },
    { color: fin.color.toLowerCase(), finish: fin.finish })),
    'Saving the colour: writing the material map and rebuilding…')
  const save = () => arr.changes.length &&
    command('construct arrange ' + project + ' ' + JSON.stringify(arr.changes), 'Saving: checking the world and rebuilding it…')
  const composer = sdk.host && sdk.host.composer
  const canAsk = !!(sessionId && composer && typeof composer.submit === 'function')
  const name = (card && card.title) || title || project
  const isWorld = !!((card && card.kind === 'world') || view.world)
  const count = card && typeof card.parts === 'number' ? card.parts : typeof parts === 'number' ? parts : null

  const press = key => control.current && control.current.key(key)
  const act = name => control.current && control.current.action(name)
  // the card's own work, with no chat: an export, a picture, a saved view (each a /construct command in the gateway)
  const follow2 = async (out, label) => {
    const file = /\(file ([^)]+)\)/.exec(out)
    if (file) { setMade({ path: file[1], label }); setNote(label + ' ready.'); return }
    const job = /job ([0-9a-f]{12})/.exec(out)
    if (!job) { setNote(out.slice(0, 300)); return }
    setNote(label + ': working…')
    for (let i = 0; i < 200; i++) {
      await sleep(2500)
      let st = ''
      try { st = await runCommand(sessionId, 'construct job ' + job[1]) } catch { continue }
      const f = /\(file ([^)]+)\)/.exec(st)
      if (f) { setMade({ path: f[1], label }); setNote(label + ' ready.'); return }
      if (/ failed/.test(st)) { setNote(st.slice(0, 300)); return }
    }
  }
  const exportAs = async kind => {
    const label = { glb: 'The glTF', godot: 'The Godot game map', fbx: 'The FBX', usd: 'The USD', usdz: 'The USDZ', obj: 'The OBJ',
      stl: 'The STL', '3mf': 'The 3MF' }[kind] || 'The export'
    setNote(label + ': exporting' + (kind === 'fbx' || kind.startsWith('usd') ? ' (through Blender, a minute or so)…' : '…'))
    try {
      const out = await runCommand(sessionId, 'construct export ' + project + ' ' + kind)
      await follow2(out, label)
    } catch (err) { setNote(errorText(err)) }
  }
  const picture = async () => {
    const cam = control.current && control.current.camera ? await control.current.camera() : null
    setNote('Making a picture from this camera…')
    try {
      const out = await runCommand(sessionId, 'construct still ' + project + ' ' + shownBuild + ' ' + JSON.stringify(cam || {}))
      await follow2(out, 'The picture')
    } catch (err) { setNote(errorText(err)) }
  }
  const saveView = async () => {
    const name = viewName.trim().replace(/\s+/g, '-').slice(0, 40)
    if (!name) return
    setNaming(false)
    setViewName('')
    const cam = control.current && control.current.camera ? await control.current.camera() : null
    if (!cam) { setNote('The camera could not be read.'); return }
    command('construct save-view ' + project + ' ' + name + ' ' + JSON.stringify(cam), 'Saving the view…')
  }
  const dropInto = async world => {   // a construct put into one of the user's worlds, then that world opened
    setChoosing(false)
    setNote('Placing it in the world…')
    try {
      const out = await runCommand(sessionId, 'construct place ' + world + ' ' + project)
      if (!/^Placed /.test(out)) throw new Error(out.slice(0, 300))
      setNote(out.replace(/\s*\(build [^)]*\)/, '').slice(0, 300) + ' Opening the world…')
      const placed = /^Placed (\S+) in /.exec(out)
      openHub('worlds', world, placed ? placed[1] : null, (/job ([0-9a-f]{12})/.exec(out) || [])[1] || null)
    } catch (err) {
      setNote(errorText(err))
    }
  }
  const ask = text => {
    if (!canAsk || busy) return
    let ok = false
    try {
      ok = composer.submit(sessionId, text)
    } catch {
      ok = false
    }
    if (!ok) notify('info', 'Open this chat to ask for that.')
  }
  const subject = '"' + name + '" (construct project ' + project + ')'
  const growing = run && !run.final ? 'growing' + (run.ticks !== null ? ': tick ' + run.ticks : '') : null

  const views = view.views || null
  const working = saving || (follow && !follow.ready) || /…$/.test(note)
  // full screen: the picture gives room to what is open under it (the library, the chosen construct's bar)
  if (card && card.kind === 'board') return jsx(BoardCard, { project, build: shownBuild, title: name, sessionId, height })
  const below = (isWorld ? 140 : 110) + (picking ? 360 : 0) + (arr.selected ? 50 : 0) + (choosing ? 200 : 0) + (fin.on ? 50 : 0)
  const frameHeight = whole ? Math.max(240, rootHeight - below) : full ? FULL_INLINE : height || 420
  const goWhole = () => {   // the same build, member and period, in a workspace tab; else grown in place
    if (openWhole('card-' + project, name, close => jsx(ConstructCard, { project, build: shownBuild, title: name, parts, sessionId,
      loaderUrl: shownBuild === build && !member ? loaderUrl : null, period: view.period || period, whole: true, onExit: close }))) return
    setFull(true)
  }
  return jsxs('div', {
    ref: rootRef,
    // whole: filling the workspace tab Hermes gives it, on an opaque ground (Hermes's page colours are see-through
    // tints over its window)
    style: whole ? Object.assign({}, S.card, { height: '100%', borderRadius: 0, margin: 0, maxWidth: 'none',
      background: 'var(--ui-bg-chrome, var(--ui-bg-sidebar, #0b0b10))', display: 'flex', flexDirection: 'column', overflowY: 'auto' })
      : full ? Object.assign({}, S.card, { maxWidth: 'none' }) : S.card,
    children: [
      jsx(Head, {
        title: name,
        meta: [count !== null ? plural(count, 'part') : null, card && card.audit_ok === false ? 'audit has errors' : null,
          card && Array.isArray(card.warnings) && card.warnings.length ? jsx('span', { title: card.warnings.join('\n'), style: { color: 'var(--ui-text-warning, #e0a040)' },
            children: plural(card.warnings.length, 'warning') }, 'w') : null,
          card && card.changed_since ? 'scene changed since' : null, growing || null],
        children: [extra ? jsx(React.Fragment, { children: extra }, 'extra') : null,
          builds && builds.length > 1 && !run ? jsx('select', {
            value: shownBuild, title: 'Step back through the rounds\' builds (the newest opens first)',
            style: { fontSize: 12, background: 'transparent', color: 'var(--ui-text-primary)', border: '1px solid var(--ui-stroke-secondary)', borderRadius: 4, padding: '2px 4px' },
            onChange: e => setChosen(BUILD_ID.test(e.target.value) ? e.target.value : null),
            children: builds.map((b, i) => jsx('option', { value: b.build,
              children: 'Round ' + (builds.length - i) + ' of ' + builds.length + (b.build === build ? ' (this message)' : '') }, b.build)) }, 'rounds') : null,
          latest && latest !== build && !chosen ? jsx('span', { style: S.chip, title: 'This message showed an earlier build; the card opens the newest',
            children: 'a newer build exists: showing it' }, 'newer') : null,
          member ? jsx(Button, { label: 'Back to the world', icon: 'arrow-left', title: member.label + ' is shown whole; the world draws an overview',
            onClick: () => setMember(null) }, 'member') : null,
          jsx(Button, { icon: 'info', active: metricsOpen, title: 'How it was made: mode, rounds, time, models; tokens and cost with your yes',
            onClick: () => setMetricsOpen(!metricsOpen) }, 'metrics'),
          whole ? (onExit ? jsx(Button, { label: 'Close', icon: 'close', title: 'Close this tab (the card stays in the chat)', onClick: onExit }, 'full') : null)
            : jsx(Button, { label: full ? 'Exit full screen' : 'Full screen', icon: full ? 'screen-normal' : 'screen-full', active: full,
              title: full ? 'Back to the card (Esc)' : 'Open it large, in a tab of its own inside Hermes', onClick: () => (full ? setFull(false) : goWhole()) }, 'full'),
          jsx(Button, { label: 'Open in browser', icon: 'link-external', disabled: !(card && card.page), onClick: () => openPath(card.page),
            title: 'Open the page in your browser' }, 'open')]
      }),
      metricsOpen ? jsx(MetricsPanel, { project }, 'metrics') : null,
      // opened right after a drop-in: the world without it would load first, then again with it; wait for the new one
      follow && !follow.ready && drop && drop.job && follow.job === drop.job
        ? jsx('div', { style: { height: frameHeight, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 24, textAlign: 'center',
            color: 'var(--ui-text-secondary)', fontSize: 13, flexDirection: 'column', gap: 12 },
            children: [jsx('div', { children: note || 'Placing it and rebuilding the world (half a minute or so for a big one)…' }, 't'),
              jsx('div', { style: { width: 240 }, children: jsx(BusyBar, {}) }, 'b')] })
        : jsx(PageFrame, { route: '/view?' + query({ project, build: shownBuild, member: member ? member.name : null }), kind: 'construct',
          loaderUrl: shownBuild === build && !member ? loaderUrl : null, height: frameHeight, onCard: setCard, onState: setView, control,
          onOpenMember: setMember,
          onArrange: setArr, onFinish: pick => setFin(f => Object.assign({}, f, { pick,
            scope: pick && pick.material ? 'material' : pick && pick.pattern ? 'kind' : 'one',
            color: (pick && pick.color) || f.color, finish: (pick && pick.finish) || 'paint' })) }),
      isWorld ? jsxs('div', {
        style: S.bar,
        children: [
          view.ready && !view.canArrange
            ? jsx('div', { style: S.meta, children: 'Built before worlds could be arranged by hand: ask Hermes to build it again to arrange it.' })
            : card && card.changed_since && !(follow && follow.ready)
            ? jsx('div', { style: S.meta, children: 'The world changed after this build: arrange its newest build (Constructs page, or ask Hermes to show it).' })
            : jsx(Button, { label: arr.on ? 'Arranging' : 'Arrange', icon: 'move', active: arr.on, disabled: !view.ready || saving,
              title: 'Move and turn the constructs yourself: click one and drag it onto anything, a floor, a table, a roof; Q/E or Shift-drag turns it (A)',
              onClick: () => { if (!control.current) return; if (fin.on) finToggle(); control.current.arrange(arr.on ? 'off' : 'on') } }),
          jsx(Button, { label: 'Add a construct', icon: 'add', active: picking, disabled: saving,
            title: 'Put one of your constructs, a shipped one or one from the gallery into this world, then drag it into place',
            onClick: () => setPicking(!picking) }),
          arr.changes.length ? jsx(Button, { label: 'Save ' + plural(arr.changes.length, 'change'), icon: 'save', disabled: saving,
            title: 'Check the world with the moves, save it and rebuild it', onClick: save }) : null,
          arr.changes.length ? jsx(Button, { label: 'Put back', icon: 'discard', disabled: saving,
            onClick: () => control.current && control.current.arrange('reset') }) : null,
          arr.on ? jsx(Button, { label: 'Undo', icon: 'debug-step-back', disabled: !arr.canUndo, title: 'The last move, unsaved (⌘Z)',
            onClick: () => control.current.arrange('undo') }) : null,
          arr.on ? jsx(Button, { label: 'Redo', icon: 'debug-step-over', disabled: !arr.canRedo, title: '⇧⌘Z', onClick: () => control.current.arrange('redo') }) : null,
          arr.on ? jsx(Button, { label: 'Snap', icon: 'symbol-ruler', active: arr.snap, title: 'Quarter-metre grid, 15° turns (N)',
            onClick: () => control.current.arrange('snap') }) : null,
          jsx(Button, { label: 'Undo last change', icon: 'debug-step-back', disabled: saving || arr.changes.length > 0,
            title: 'The world as it was before its last saved change (yours or the agent\'s)',
            onClick: () => command('construct undo ' + project, 'Undoing the last change…') }),
          note ? jsxs('div', { style: Object.assign({}, S.meta, { flex: '1 1 260px', whiteSpace: 'normal', display: 'flex', flexDirection: 'column', gap: 4 }),
            children: [jsx('div', { children: follow && !follow.ready && !/…$/.test(note) ? note + ' Rebuilding…' : note }, 't'), working ? jsx(BusyBar, {}, 'b') : null] }) : null
        ]
      }) : null,
      isWorld && arr.on && arr.selected ? jsxs('div', {
        style: S.bar,
        children: [
          jsx('div', { style: Object.assign({}, S.title, { fontSize: 12, maxWidth: 220 }), children: arr.several > 1 ? arr.several + ' chosen' : arr.selected }),
          arr.hits.length ? jsx('span', { style: { color: 'var(--ui-text-warning, #e0a040)', fontSize: 12 }, title: 'Its parts meet theirs: move it clear before saving',
            children: 'runs into ' + arr.hits.join(', ') }) : null,
          jsx(Button, { label: 'Turn 90°', icon: 'refresh', title: 'Q / E turn 15° (Shift: 1°)', onClick: () => control.current.arrange('turn', 90) }),
          jsx(Button, { label: 'Lift', icon: 'arrow-up', title: 'PgUp (Shift: 0.5 m); it lands on what is under it when you save',
            onClick: () => control.current.arrange('lift', 0.25) }),
          jsx(Button, { label: 'Lower', icon: 'arrow-down', title: 'PgDn', onClick: () => control.current.arrange('lift', -0.25) }),
          jsx(Button, { label: 'Put back', icon: 'discard', title: 'Where it was (⌫)', onClick: () => control.current.arrange('put-back') }),
          jsx('div', { style: S.sep }),
          jsx(Button, { label: 'Duplicate', icon: 'copy', disabled: saving || arr.changes.length > 0, title: 'Another one beside it (save your moves first)',
            onClick: () => command('construct duplicate ' + project + ' ' + arr.selected, 'Duplicating ' + arr.selected + '…') }),
          jsx(Button, { label: 'Remove', icon: 'trash', disabled: saving || arr.changes.length > 0, title: 'Take it out of the world (Undo last change brings it back)',
            onClick: () => command('construct remove ' + project + ' ' + arr.selected, 'Removing ' + arr.selected + '…') })
        ]
      }) : null,
      fin.on ? jsxs('div', { style: S.bar, children: fin.pick ? [
          jsx('div', { style: Object.assign({}, S.title, { fontSize: 12, maxWidth: 240 }), title: fin.pick.part,
            children: fin.pick.label + (fin.pick.placement ? ' in ' + fin.pick.placement : '') }),
          jsx('input', { type: 'color', value: fin.color, title: 'Its colour',
            onChange: e => { const c = e.target.value; setFin(f => Object.assign({}, f, { color: c })); finPreview(c) },
            style: { width: 34, height: 24, padding: 0, border: '1px solid var(--ui-stroke-secondary)', borderRadius: 6, background: 'transparent', cursor: 'pointer' } }),
          jsx('input', { value: fin.color, maxLength: 7, title: '#rrggbb', spellCheck: false,
            onChange: e => { const c = e.target.value.trim(); setFin(f => Object.assign({}, f, { color: c })); if (HEXCOL.test(c)) finPreview(c) },
            style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)', background: 'transparent',
              color: 'var(--ui-text-primary)', width: 74 } }),
          jsx('select', { value: fin.finish, title: 'What it is made of: exports and Blender read the finish',
            onChange: e => { const v = e.target.value; setFin(f => Object.assign({}, f, { finish: v })) },
            style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)', background: 'transparent',
              color: 'var(--ui-text-primary)' },
            children: FINISH_NAMES.map(n => jsx('option', { value: n, children: { brushed: 'brushed metal' }[n] || n }, n)) }),
          fin.pick.material || fin.pick.pattern ? jsx('select', { value: fin.scope, title: 'What changes: the whole material, every part of its kind, or this part',
            onChange: e => { const scope = e.target.value; setFin(f => Object.assign({}, f, { scope })); finPreview(fin.color, scope) },
            style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)', background: 'transparent',
              color: 'var(--ui-text-primary)', maxWidth: 240 },
            children: [fin.pick.material ? jsx('option', { value: 'material', children: 'Everything in ' + fin.pick.material + (fin.pick.together > 1 ? ' (' + fin.pick.together + ' parts)' : '') }, 'material') : null,
              fin.pick.pattern ? jsx('option', { value: 'kind', children: 'Every ' + fin.pick.pattern + ' (' + fin.pick.siblings + ')' }, 'kind') : null,
              jsx('option', { value: 'one', children: 'This part only' }, 'one')].filter(Boolean) }) : null,
          jsx(Button, { label: 'Save colour', icon: 'save', disabled: saving || !HEXCOL.test(fin.color),
            title: 'Write it into the construct\'s material map and rebuild: the solid view, Blender and every export follow', onClick: finSave }),
          !isWorld ? jsx(Button, { label: 'Undo last colour', icon: 'debug-step-back', disabled: saving,
            onClick: () => command('construct undo ' + project, 'Undoing the last colour…') }) : null]
        : [jsx('div', { style: S.meta, children: isWorld
            ? 'Click a part to choose its colour and what it is made of. A colour chosen here changes this world only.'
            : 'Click a part to choose its colour and what it is made of. Worlds keep their own copies: they change only when refreshed.' }, 'h')] }) : null,
      fin.on && fin.pick && isWorld ? jsx('div', { style: Object.assign({}, S.meta, { padding: '0 12px 8px' }), children:
        'In this world only' + (fin.pick.shared && fin.pick.shared.length > 1 ? ': every ' + (fin.pick.title || 'copy') + ' here changes (' + fin.pick.shared.join(', ') + ')' : '') +
        '. Your own ' + (fin.pick.title || 'construct') + ' and other worlds stay as they are; Undo last change puts it back.' }) : null,
      isWorld && picking ? jsx(Picker, { onPick: place, exclude: project }) : null,
      !isWorld && choosing ? jsx(WorldChooser, { onPick: dropInto }) : null,
      naming ? jsxs('div', { style: S.bar, children: [
        jsx('input', { value: viewName, autoFocus: true, placeholder: 'Name this view: the salon, the hero car…', onChange: e => setViewName(e.target.value),
          onKeyDown: e => { if (e.key === 'Enter') saveView(); if (e.key === 'Escape') setNaming(false) },
          style: { font: 'inherit', fontSize: 12, padding: '4px 8px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)',
            background: 'transparent', color: 'var(--ui-text-primary)', width: 260 } }),
        jsx(Button, { label: 'Save', icon: 'check', disabled: !viewName.trim(), onClick: saveView })] }) : null,
      (!isWorld && note) || made ? jsxs('div', { style: Object.assign({}, S.bar, { gap: 8 }), children: [
        !isWorld && note ? jsxs('div', { style: Object.assign({}, S.meta, { display: 'flex', flexDirection: 'column', gap: 4 }),
          children: [jsx('div', { children: note }, 't'), working ? jsx(BusyBar, {}, 'b') : null] }) : null,
        made ? jsx(Button, { label: 'Open ' + made.label.replace(/^The /, ''), icon: 'link-external', onClick: () => openPath(made.path) }) : null,
        made ? jsx('div', { style: Object.assign({}, S.meta, { whiteSpace: 'normal' }), children: made.path }) : null] }) : null,
      jsxs('div', {
        style: S.bar,
        children: [
          views && views.length > 1 ? jsx('select', {
            value: '', title: 'Go to a view', disabled: !view.ready,
            onChange: e => { if (e.target.value && control.current) control.current.view(e.target.value) },
            style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)',
              background: 'transparent', color: 'var(--ui-text-primary)', maxWidth: 220 },
            children: [jsx('option', { value: '', children: 'Views…' }, '_')].concat(views.map(v => jsx('option', { value: v.id, children: v.label }, v.id)))
          }) : null,
          view.canAct ? jsx(Button, { label: 'Skip', icon: 'debug-continue', disabled: !view.ready, title: 'Finish the assembly at once (F)',
            onClick: () => act('skip') }) : null,
          jsx(Button, { label: 'Provenance', icon: 'eye', active: view.mode === 'provenance', disabled: !view.ready,
            title: 'How each part is known (P)', onClick: () => act('provenance') }),
          jsx(Button, { label: 'Solid', icon: 'circle-filled', active: view.solid, disabled: !view.ready || !view.hasSolid,
            title: 'The surfaces as a solid (S)', onClick: () => act('solid') }),
          view.canFinish && view.hasSolid ? jsx(Button, { label: fin.on ? 'Finishing' : 'Finish', icon: 'symbol-color', active: fin.on,
            disabled: !view.ready || saving, title: 'Choose the colours and materials yourself: click a part in the solid view', onClick: finToggle }) : null,
          jsx(Button, { label: 'Replay', icon: 'debug-restart', disabled: !view.ready, title: 'Build it again (R)',
            onClick: () => act('replay') }),
          view.hasReading ? jsx(Button, { label: 'How to read it', icon: 'info', disabled: !view.ready, title: 'What the run\'s picture shows (H)',
            onClick: () => press('h') }) : null,
          view.canAct ? jsx(Button, { label: 'Keys', icon: 'keyboard', disabled: !view.ready, title: 'Every key (?)', onClick: () => act('keys') }) : null,
          jsx('div', { style: S.sep }),
          jsx(Button, { label: 'Picture', icon: 'device-camera', disabled: !view.ready, title: 'A 2560 × 1440 picture from where the camera is now',
            onClick: picture }),
          isWorld && view.canAct ? jsx(Button, { label: 'Save view', icon: 'bookmark', active: naming, disabled: !view.ready,
            title: 'Keep this camera as a named view of the world', onClick: () => setNaming(!naming) }) : null,
          jsx(ExportMenu, { disabled: !view.ready, world: isWorld, onPick: exportAs }),
          canAsk ? jsx('div', { style: S.sep }) : null,
          canAsk ? jsx(Button, { label: 'Export a glTF', icon: 'package', disabled: busy,
            onClick: () => ask('Export the construct ' + subject + ' as a glTF (.glb) with construct_export and show me the file.') }) : null,
          canAsk ? jsx(Button, { label: 'More detail', icon: 'sparkle', disabled: busy, title: 'Make it more detailed, keep every part',
            onClick: () => ask('Make the construct ' + subject + ' more detailed: keep every part, add true detail where its identity lives, then check, build and show it.') }) : null,
          !isWorld ? jsx(Button, { label: 'Place in a world', icon: 'globe', active: choosing, disabled: !card,
            title: 'Drop it into one of your worlds, then drag it where it belongs', onClick: () => setChoosing(!choosing) }) : null,
          canAsk ? jsx(Button, { label: 'Review it', icon: 'search', disabled: busy,
            onClick: () => ask('Review the construct ' + subject + ' as an art director with construct_review: show me the hero and the sheets, and say what to improve first.') }) : null
        ]
      })
    ]
  })
}

// ---------------------------------------------------------------------------- a model kit

function KitCard({ project, kit, loaderUrl, sessionId, height }) {
  const control = useRef(null)
  const [card, setCard] = useState(null)
  const [tab, setTab] = useState('assembly')
  const [view, setView] = useState({ ready: false, step: 0 })
  const [goTo, setGoTo] = useState(0)
  const steps = card && typeof card.steps === 'number' ? card.steps : 0
  const has3d = !card || card.has_3d !== false
  const page = has3d ? tab : 'booklet'
  const step = view.step || (view.ready ? 1 : 0)
  useEffect(() => {
    if (goTo && page === 'assembly' && view.ready && control.current) {
      control.current.step(goTo)
      setGoTo(0)
    }
  }, [goTo, page, view.ready])
  const openSteps = useCallback(n => {
    setTab('assembly')
    setGoTo(n)
  }, [])
  const title = (card && card.title) || project
  return jsxs('div', {
    style: S.card,
    children: [
      jsx(Head, {
        icon: 'extensions', title: title + ', model kit',
        meta: [card ? plural(card.pieces || 0, 'piece') : null, card ? plural(card.plates || 0, 'plate') : null,
          steps ? plural(steps, 'step') : null],
        children: [
          has3d ? jsx(Button, { label: 'Steps in 3D', icon: 'symbol-structure', active: page === 'assembly', onClick: () => setTab('assembly') }, 'a') : null,
          jsx(Button, { label: 'Booklet', icon: 'book', active: page === 'booklet', onClick: () => setTab('booklet') }, 'b'),
          jsx(Button, { label: '', icon: 'folder-opened', title: 'Show the kit’s files (plates, pieces, booklet)', disabled: !(card && card.folder),
            onClick: () => revealPath(card.folder) }, 'f')
        ]
      }),
      jsx(PageFrame, { route: '/kit?' + query({ project, kit, page }), kind: page,
        loaderUrl: page === 'assembly' || !has3d ? loaderUrl : null, height: height || 460, onCard: setCard,
        onState: s => setView({ ready: s.ready, step: s.step }), control, onOpenSteps: openSteps }, page),
      page === 'assembly' ? jsxs('div', {
        style: S.bar,
        children: [
          jsx(Button, { label: 'Back', icon: 'arrow-left', disabled: !view.ready || step <= 1, onClick: () => control.current && control.current.key('ArrowLeft') }),
          jsx(Button, { label: 'Next', icon: 'arrow-right', disabled: !view.ready || (steps && step >= steps), onClick: () => control.current && control.current.key('ArrowRight') }),
          jsx('div', { style: S.meta, children: view.ready && steps ? 'step ' + Math.max(1, step) + ' of ' + steps : '' }),
          jsx('div', { style: S.grow }),
          jsx(Button, { label: 'First step', icon: 'debug-restart', disabled: !view.ready, onClick: () => control.current && control.current.step(1) }),
          jsx(Button, { label: 'Open the booklet', icon: 'link-external', disabled: !(card && card.booklet), onClick: () => openPath(card.booklet),
            title: 'The booklet in your browser, to print' })
        ]
      }) : null
    ]
  })
}

// ---------------------------------------------------------------------------- glTF: a turnable model

const live3d = new Set() // the viewers holding a WebGL context, so a long chat never holds too many
const LIVE_MAX = 6

// The part a mesh belongs to, by id: Construct's glTF marks each part's node with its record (userData.construct:
// id, label, role, certainty) and the nodes under it (its mesh, its piece of a physics body) with the part's id;
// another glTF falls back to the nearest named node.
function partOf(object) {
  let named = ''
  for (let o = object; o && o.type !== 'Scene'; o = o.parent) {
    const c = o.userData && o.userData.construct
    if (c && typeof c.part === 'string') return c.part
    if (c && typeof c.id === 'string' && !c.format) return c.id
    if (!named && o.name && !o.isMesh && !/^stage-\d+$/.test(o.name) && !(c && c.format)) named = o.name
  }
  return named || (object && object.name) || ''
}

function partName(id, records) {
  if (!id) return ''
  const c = (records && records.get(id)) || {}
  const label = typeof c.label === 'string' && c.label !== id ? c.label + ' (' + id + ')' : str(id, 120)
  return [label, typeof c.certainty === 'string' ? c.certainty.replace('_', ' ') : '', typeof c.role === 'string' ? c.role : ''].filter(Boolean).join(', ')
}

function ModelViewer({ load, height, onInfo }) {
  const boxRef = useRef(null)
  const canvasRef = useRef(null)
  // a canvas whose WebGL context was given up (off screen, or dropped by the browser) never gets it back: the
  // next time the view opens it gets a new canvas
  const [canvasKey, setCanvasKey] = useState(0)
  const api = useRef({})
  const [state, setState] = useState({ phase: 'waiting', error: '' })
  const [hover, setHover] = useState('')
  const [picked, setPicked] = useState('')
  const [clips, setClips] = useState([])
  const [playing, setPlaying] = useState('')
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    const box = boxRef.current
    if (!box || typeof IntersectionObserver !== 'function') {
      setVisible(true)
      return undefined
    }
    const io = new IntersectionObserver(entries => entries.forEach(e => setVisible(e.isIntersecting)), { rootMargin: '200px' })
    io.observe(box)
    return () => io.disconnect()
  }, [])

  useEffect(() => {
    if (!visible) return undefined
    if (typeof THREE_BUNDLE === 'undefined') {
      setState({ phase: 'failed', error: 'The 3D viewer is not in this build of the plugin.' })
      return undefined
    }
    const T = THREE_BUNDLE
    const canvas = canvasRef.current
    if (canvas && canvas.dataset.spent) {
      setCanvasKey(k => k + 1)
      return undefined
    }
    const dropped = () => {
      canvas.dataset.spent = '1'
      if (!disposed) setCanvasKey(k => k + 1)
    }
    canvas.addEventListener('webglcontextlost', dropped)
    let disposed = false
    let renderer = null
    let frame = 0
    let controls = null
    let mixer = null
    let root = null
    const me = {}
    live3d.add(me)
    if (live3d.size > LIVE_MAX) {
      setState({ phase: 'paused', error: '' })
      live3d.delete(me)
      return undefined
    }
    setState({ phase: 'loading', error: '' })
    Promise.resolve(load()).then(buffer => {
      if (disposed) return
      try {
        renderer = new T.WebGLRenderer({ canvas, antialias: true })
      } catch (e) {
        setState({ phase: 'failed', error: 'WebGL is not available here (' + String(e && e.message || e).slice(0, 80) + ').' })
        return
      }
      renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1))
      renderer.outputColorSpace = T.SRGBColorSpace
      const scene = new T.Scene()
      scene.background = new T.Color(FRAME_BG)
      scene.add(new T.HemisphereLight(0xffffff, 0x30283a, 1.6))
      const sun = new T.DirectionalLight(0xffffff, 1.8)
      sun.position.set(3, 5, 4)
      scene.add(sun)
      const camera = new T.PerspectiveCamera(38, 1, 0.001, 100000)
      new T.GLTFLoader().parse(buffer, '', gltf => {
        if (disposed) return
        root = gltf.scene
        root.traverse(o => {
          if (o.isMesh) o.material = Array.isArray(o.material) ? o.material.map(m => m.clone()) : o.material.clone()
        })
        scene.add(root)
        const bounds = new T.Box3().setFromObject(root)
        const size = bounds.getSize(new T.Vector3())
        const centre = bounds.getCenter(new T.Vector3())
        const radius = Math.max(size.length() / 2, 0.001)
        camera.position.copy(centre).add(new T.Vector3(radius * 1.5, radius * 0.9, radius * 2.1))
        camera.near = radius / 200
        camera.far = radius * 200
        camera.updateProjectionMatrix()
        controls = new T.OrbitControls(camera, canvas)
        controls.target.copy(centre)
        controls.enableDamping = true
        controls.update()
        const grid = new T.GridHelper(radius * 4, 20, 0x5a4a6a, 0x2a2232)
        grid.position.set(centre.x, bounds.min.y, centre.z)
        scene.add(grid)
        mixer = new T.AnimationMixer(root)
        const names = gltf.animations.map(a => a.name)
        setClips(names)
        const records = new Map()
        const meshesOf = new Map()
        root.traverse(o => {
          const c = o.userData && o.userData.construct
          if (c && typeof c.id === 'string' && !c.format) records.set(c.id, c)
          if (o.isMesh) {
            const id = partOf(o)
            if (id) meshesOf.set(id, (meshesOf.get(id) || []).concat([o]))
          }
        })
        api.current.records = records
        const parts = meshesOf
        if (onInfo) onInfo({ parts: records.size || parts.size, size: [size.x, size.y, size.z], animations: names })   // named parts, as the facts below count them (some are lines only)
        api.current.play = name => {
          const clip = gltf.animations.find(a => a.name === name)
          if (!clip || !mixer) return
          mixer.stopAllAction()
          const action = mixer.clipAction(clip)
          action.reset()
          action.setLoop(/^idle/.test(name) ? T.LoopRepeat : T.LoopOnce, Infinity)
          action.clampWhenFinished = true
          action.play()
          setPlaying(name)
        }
        api.current.stop = () => {
          if (mixer) mixer.stopAllAction()
          setPlaying('')
        }
        api.current.reset = () => {
          camera.position.copy(centre).add(new T.Vector3(radius * 1.5, radius * 0.9, radius * 2.1))
          controls.target.copy(centre)
          controls.update()
        }
        let lit = null
        const light = (id, on) => {
          (meshesOf.get(id) || []).forEach(o => {
            (Array.isArray(o.material) ? o.material : [o.material]).forEach(m => m && m.emissive && m.emissive.setHex(on ? 0x553366 : 0x000000))
          })
        }
        api.current.select = part => {
          light(lit, false)
          lit = part
          light(lit, true)
        }
        setState({ phase: 'ready', error: '' })
      }, err => setState({ phase: 'failed', error: 'The model could not be read: ' + String(err && err.message || err).slice(0, 120) }))
      const ray = new T.Raycaster()
      const at = new T.Vector2()
      const pick = event => {
        if (!root) return null
        const r = canvas.getBoundingClientRect()
        at.set(((event.clientX - r.left) / r.width) * 2 - 1, -((event.clientY - r.top) / r.height) * 2 + 1)
        ray.setFromCamera(at, camera)
        const hit = ray.intersectObject(root, true).find(h => h.object.isMesh && h.object.visible)
        return hit ? partOf(hit.object) : null
      }
      let last = 0
      const move = event => {
        const now = performance.now()
        if (now - last < 50) return
        last = now
        const p = pick(event)
        setHover(partName(p, api.current.records))
      }
      let down = null
      const press = event => {
        down = [event.clientX, event.clientY]
      }
      const click = event => {
        if (!down || Math.abs(event.clientX - down[0]) + Math.abs(event.clientY - down[1]) > 4) return
        const p = pick(event)
        if (api.current.select) api.current.select(p)
        setPicked(partName(p, api.current.records))
      }
      canvas.addEventListener('pointermove', move)
      canvas.addEventListener('pointerdown', press)
      canvas.addEventListener('pointerup', click)
      const fit = () => {
        const w = Math.max(1, canvas.clientWidth)
        const h = Math.max(1, canvas.clientHeight)
        if (canvas.width !== Math.floor(w * renderer.getPixelRatio()) || canvas.height !== Math.floor(h * renderer.getPixelRatio())) {
          renderer.setSize(w, h, false)
          camera.aspect = w / h
          camera.updateProjectionMatrix()
        }
      }
      const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(fit) : null
      if (ro) ro.observe(canvas)
      const clock = new T.Clock()
      const tick = () => {
        if (disposed) return
        fit()
        const dt = clock.getDelta()
        if (mixer) mixer.update(dt)
        if (controls) controls.update()
        renderer.render(scene, camera)
        frame = requestAnimationFrame(tick)
      }
      frame = requestAnimationFrame(tick)
      me.stop = () => {
        canvas.removeEventListener('pointermove', move)
        canvas.removeEventListener('pointerdown', press)
        canvas.removeEventListener('pointerup', click)
        if (ro) ro.disconnect()
      }
    }, err => !disposed && setState({ phase: 'failed', error: errorText(err) }))
    return () => {
      disposed = true
      live3d.delete(me)
      cancelAnimationFrame(frame)
      if (me.stop) me.stop()
      if (controls) controls.dispose()
      if (root) {
        root.traverse(o => {
          if (o.geometry) o.geometry.dispose()
          if (o.material) (Array.isArray(o.material) ? o.material : [o.material]).forEach(m => m.dispose())
        })
      }
      canvas.removeEventListener('webglcontextlost', dropped)
      if (renderer) {
        renderer.dispose()
        if (typeof renderer.forceContextLoss === 'function') renderer.forceContextLoss()
        canvas.dataset.spent = '1'
      }
      api.current = {}
      setClips([])
      setPlaying('')
    }
  }, [visible, load, canvasKey])

  const ready = state.phase === 'ready'
  return jsxs('div', {
    style: { display: 'flex', flexDirection: 'column' },
    children: [
      jsxs('div', {
        ref: boxRef,
        style: Object.assign({}, S.frameBox, { height: height || 420 }),
        children: [
          jsx('canvas', { key: canvasKey, ref: canvasRef, style: { display: 'block', width: '100%', height: '100%', cursor: hover ? 'pointer' : 'grab', touchAction: 'none' } }),
          hover || picked ? jsx('div', { style: S.tip, children: hover || picked }) : null,
          !ready ? jsx('div', { style: S.wait, children: state.error || (state.phase === 'paused' ? 'Scroll here again to turn it (a few other 3D views are open).' : 'Opening the model…') }) : null
        ]
      }),
      jsxs('div', {
        style: S.bar,
        children: [
          jsx(Button, { label: 'Reset view', icon: 'screen-full', disabled: !ready, onClick: () => api.current.reset && api.current.reset() }),
          ...clips.slice(0, 8).map(name => jsx(Button, { label: name.replace(/^open:/, '').replace(/-open$/, ''), icon: 'play',
            active: playing === name, disabled: !ready, title: 'Play the ' + name + ' animation',
            onClick: () => api.current.play && api.current.play(name) }, name)),
          clips.length > 8 ? jsx('div', { style: S.meta, children: '+' + (clips.length - 8) + ' more animations' }) : null,
          playing ? jsx(Button, { label: 'Stop', icon: 'debug-stop', onClick: () => api.current.stop && api.current.stop() }) : null,
          jsx('div', { style: S.grow }),
          jsx('div', { style: S.meta, children: picked ? 'selected: ' + picked : 'hover a part for its name; click to select' })
        ]
      })
    ]
  })
}

function Facts({ rows }) {
  return jsx('div', {
    style: S.rows,
    children: rows.filter(r => r && r[1]).flatMap((r, i) => [
      jsx('div', { style: S.key, children: r[0] }, 'k' + i),
      jsx('div', { style: S.value, children: r[1] }, 'v' + i)
    ])
  })
}

function boundsText(b) {
  if (!b || !Array.isArray(b.m) || !Array.isArray(b.mm)) return ''
  return b.m.map(v => String(v)).join(' × ') + ' m (' + b.mm.map(v => String(v)).join(' × ') + ' mm)'
}

function Names({ names, total }) {
  const [open, setOpen] = useState(false)
  if (!Array.isArray(names) || !names.length) return null
  const list = names.filter(n => typeof n === 'string').slice(0, 60)
  return jsxs('div', {
    style: { padding: '0 12px 10px' },
    children: [
      jsx(Button, { label: (open ? 'Hide' : 'Show') + ' the parts (' + (total || list.length) + ')', icon: open ? 'chevron-up' : 'chevron-down',
        onClick: () => setOpen(!open) }),
      open ? jsx('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 8 },
        children: list.map((n, i) => jsx('span', { style: S.chip, children: n }, i)) }) : null
    ]
  })
}

// What a verified export holds (construct_export's read-back): for every format; the CAD formats show only this.
function ExportFacts({ verified, format }) {
  const v = verified || {}
  const made = v.construct || {}
  const surfaces = v.surfaces && typeof v.surfaces === 'object' ? Object.keys(v.surfaces).map(k => k + ' ' + v.surfaces[k]).join(', ') : ''
  const rows = [
    ['file', [str(v.file, 120), str(v.size, 20) ? '(' + str(v.size, 20) + ')' : ''].filter(Boolean).join(' ')],
    ['size', boundsText(v.bounds)],
    format === 'step' ? ['products', num(v.products) !== null ? v.products + ' (solids ' + (v.solids || 0) + ', faces ' + (v.faces || 0) + ')' : ''] : null,
    format === 'step' && surfaces ? ['surfaces', surfaces] : null,
    (format === 'step' || format === 'fcstd') && num(made.exact) !== null ? ['CAD shapes', made.exact + ' exact, ' + (made.faceted || 0) + ' faceted'] : null,
    format === 'fcstd' && num(v.solids) !== null ? ['solids', v.solids + ' named, in ' + (v.objects || 0) + ' objects'] : null,
    num(made.joints) !== null ? ['joints', String(made.joints)] : null,
    (format === 'stl' || format === '3mf') && num(v.triangles) !== null ? ['triangles', String(v.triangles)] : null,
    format === 'obj' && num(v.objects) !== null ? ['objects', v.objects + ' named, ' + (v.faces || 0) + ' faces'] : null,
    format === 'glb' && num(v.named_parts) !== null ? ['parts', v.named_parts + ' named, ' + (v.nodes || 0) + ' nodes, ' + (v.meshes || 0) + ' meshes'] : null,
    format === 'glb' && Array.isArray(v.animations) ? ['animations', v.animations.length ? v.animations.map(a => str(a.name, 60) + ' ' + a.seconds + ' s').join(', ') : 'none'] : null,
    made.left_out ? ['left out', str(made.left_out, 300)] : null,
    made.invalid ? ['invalid', str(made.invalid, 300)] : null,
    v.error ? ['read-back', str(v.error, 300)] : null
  ]
  return jsxs('div', { children: [jsx(Facts, { rows }),
    jsx(Names, { names: v.part_names, total: num(v.named_parts) || num(v.products) || num(v.solids) || num(v.objects) })] })
}

function formatOf(name) {
  const m = /\.([a-z0-9]+)$/i.exec(String(name || ''))
  const ext = m ? m[1].toLowerCase() : ''
  return ext === 'stp' ? 'step' : ext
}

function ExportCard({ name, path, format, verified, load, project, height }) {
  const [info, setInfo] = useState(null)
  const glb = format === 'glb'
  const meta = glb && info ? [plural(info.parts, 'part'), info.animations.length ? plural(info.animations.length, 'animation') : null]
    : [str(verified && verified.size, 20)]
  return jsxs('div', {
    style: S.card,
    children: [
      jsx(Head, {
        icon: glb ? 'symbol-structure' : 'file-binary', title: name || (format.toUpperCase() + ' export'), meta,
        children: [jsx(Button, { label: 'Show in folder', icon: 'folder-opened', disabled: !path, onClick: () => revealPath(path) }, 'r'),
          jsx(Button, { label: 'Open', icon: 'link-external', disabled: !path, title: 'Open it in the program your computer uses for ' + format.toUpperCase(),
            onClick: () => openPath(path) }, 'o')]
      }),
      glb && load ? jsx(ModelViewer, { load, height, onInfo: setInfo }) : null,
      verified ? jsxs('div', {
        children: [jsx('div', { style: Object.assign({}, S.meta, { padding: '8px 12px 0' }), children: 'Verified from the written file' + (project ? ' of ' + project : '') }, 'h'),
          jsx(ExportFacts, { verified, format }, 'f')] }) : null
    ]
  })
}

// ---------------------------------------------------------------------------- the tool media renderer

function ToolMedia({ file, result, sessionId, fallback }) {
  const path = String((file && file.path) || '')
  const r = parsed(result)
  const kitMatch = SHOWN_KIT.exec(path)
  const isLoader = /(^|[\\/])loader\.html$/.test(path)
  const format = formatOf(path)
  const [url, setUrl] = useState(null)
  useEffect(() => {
    let live = true
    if (!isLoader || !file || typeof file.resolveUrl !== 'function') return undefined
    Promise.resolve(file.resolveUrl()).then(
      u => live && setUrl(typeof u === 'string' && u.startsWith('data:') ? u.replace(/^data:[^;,]*/, 'data:text/html') : ''),
      () => live && setUrl('')
    )
    return () => {
      live = false
    }
  }, [path, isLoader])
  const loadModel = useCallback(async () => {
    let u = null
    try {
      u = file && typeof file.resolveUrl === 'function' ? await file.resolveUrl() : null
    } catch {
      u = null
    }
    if (typeof u === 'string' && u.startsWith('data:')) return dataUrlBuffer(u)
    // a model larger than the host's data-address cap comes from the plugin's backend, by its id
    const item = r && BUILD.test(String(r.item || '')) && SLUG.test(String(r.project || '')) ? r.item : null
    if (!item) throw new Error('the model is too large to show here; open it from its folder')
    const got = await rest('/item?' + query({ project: r.project, item }), { timeoutMs: 120000 })
    if (!got || typeof got.data_url !== 'string' || got.data_url.length > MODEL_MAX * 1.4) throw new Error('the model could not be read')
    return dataUrlBuffer(got.data_url)
  }, [path])

  if (typeof sdk.SandboxedFrame !== 'function' && isLoader) return fallback || null
  if (isLoader && kitMatch) {
    if (url === null) return jsx('div', { style: Object.assign({}, S.card, { height: 120 }) })
    return jsx(KitCard, { project: kitMatch[1], kit: kitMatch[2], loaderUrl: url || null, sessionId })
  }
  if (isLoader) {
    const ids = buildOf(file, result)
    if (!ids) return fallback || null
    if (url === null) return jsx('div', { style: Object.assign({}, S.card, { height: 120 }) }) // the loader's address is on its way
    // without the host's address for the loader (''), the card reads the loader from the plugin's backend instead
    if (r && r.shown_as === 'board' && r.project === ids.project && r.build === ids.build) {
      return jsx(BoardCard, { project: ids.project, build: ids.build, title: str(r.title, 160), sessionId, loaderUrl: url || null })
    }
    return jsx(ConstructCard, { project: ids.project, build: ids.build, title: ids.title, parts: ids.parts, sessionId,
      loaderUrl: url || null, jobId: ids.jobId })
  }
  if (format === 'glb' || CAD.test(path)) {
    const verified = r && r.file_path === path ? r.verified : r && r.verified_step && /\.(step|stp)$/i.test(path) ? r.verified_step : null
    return jsx(ExportCard, { name: path.split(/[\\/]/).pop(), path, format, verified: verified && typeof verified === 'object' ? verified : null,
      load: format === 'glb' ? loadModel : null, project: r && SLUG.test(String(r.project || '')) ? r.project : '' })
  }
  return fallback || null
}

// ---------------------------------------------------------------------------- the Constructs page

let pending = { tab: null, project: null, drop: null }
const hubListeners = new Set()

function openHub(tab, project, select, job) {
  pending = { tab: tab || null, project: project || null, drop: select || job ? { select: select || null, job: job || null } : null }
  hubListeners.forEach(fn => fn())
  if (sdk.host && typeof sdk.host.navigate === 'function') sdk.host.navigate(HUB)
}

// previews load when they come into view, a few at a time: a library of a hundred tiles never asks the gateway
// for a hundred pictures at once
const IMG_QUEUE = { running: 0, waiting: [] }
function queued(task) {
  return new Promise((resolve, reject) => {
    const go = () => {
      IMG_QUEUE.running++
      task().then(resolve, reject).finally(() => {
        IMG_QUEUE.running--
        const next = IMG_QUEUE.waiting.shift()
        if (next) next()
      })
    }
    if (IMG_QUEUE.running < 4) go(); else IMG_QUEUE.waiting.push(go)
  })
}

function Img({ load, deps, icon }) {
  const [src, setSrc] = useState(null)
  const [seen, setSeen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (seen || !box.current || typeof IntersectionObserver !== 'function') { if (!seen) setSeen(true); return undefined }
    const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { setSeen(true); io.disconnect() } }, { rootMargin: '200px' })
    io.observe(box.current)
    return () => io.disconnect()
  }, [seen])
  useEffect(() => {
    let live = true
    if (!load || !seen) return undefined
    queued(() => (live ? load() : Promise.resolve(null))).then(
      t => live && t && typeof t.data_url === 'string' && /^data:image\/(png|jpeg);base64,/.test(t.data_url) && setSrc(t.data_url),
      () => {}
    )
    return () => {
      live = false
    }
  }, deps.concat([seen]))
  return jsx('div', {
    ref: box,
    style: { aspectRatio: '16 / 10', width: '100%', flexShrink: 0, background: FRAME_BG, display: 'flex', alignItems: 'center',
      justifyContent: 'center', overflow: 'hidden' },
    children: src ? jsx('img', { src, alt: '', style: { width: '100%', height: '100%', objectFit: 'cover' } }) : jsx(Icon, { name: icon || 'symbol-structure' })
  })
}

// a historical construct's marks: Then & Now, and the grade its audit computed (never its claim)
function historyBadges(row) {
  if (!row || !row.historical || !row.history) return []
  const grade = row.history.grade
  return [jsx('span', { style: Object.assign({}, S.chip, { color: 'var(--ui-text-primary)', borderColor: 'var(--ui-text-tertiary)' }),
      title: row.history.periods.map(p => p.label + (p.date ? ' (' + p.date + ')' : '')).join(', '), children: 'Then & Now' }, 'tn'),
    grade ? jsx('span', { style: S.chip, title: 'The evidence grade the audit computed for ' + (row.history.periods.find(p => p.id === row.history.default) || {}).label,
      children: grade.charAt(0) + grade.slice(1).toLowerCase() }, 'g') : null].filter(Boolean)
}

function Tile({ title, lines, badge, badges, image, onOpen, actions }) {
  return jsxs('div', {
    style: { display: 'flex', flexDirection: 'column', borderRadius: 10, overflow: 'hidden', border: '1px solid var(--ui-stroke-secondary)', minWidth: 0 },
    children: [
      jsxs('button', {
        type: 'button', onClick: onOpen, title,
        style: { display: 'flex', flexDirection: 'column', textAlign: 'left', padding: 0, cursor: onOpen ? 'pointer' : 'default',
          background: 'transparent', border: 0, minWidth: 0 },
        children: [
          image,
          jsxs('div', {
            style: { padding: '8px 10px', display: 'flex', flexDirection: 'column', gap: 3, minWidth: 0 },
            children: [
              jsxs('div', { style: { display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 },
                children: [jsx('div', { style: S.title, children: title }), badge ? jsx('span', { style: S.chip, children: badge }) : null] }),
              badges && badges.length ? jsx('div', { style: { display: 'flex', gap: 6, flexWrap: 'wrap', margin: '2px 0 1px' }, children: badges }) : null,
              ...(lines || []).filter(Boolean).map((l, i) => jsx('div', { style: Object.assign({}, S.meta, { whiteSpace: 'normal' }), children: l }, i))
            ]
          })
        ]
      }),
      actions ? jsx('div', { style: { display: 'flex', gap: 6, padding: '0 10px 10px', flexWrap: 'wrap', alignItems: 'center' }, children: actions }) : null
    ]
  })
}

const GRID = { display: 'grid', gap: 14, gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))' }

function itemIcon(item) {
  return { film: 'device-camera-video', kit: 'extensions', run: 'graph-line', compare: 'graph', plates: 'layers', export: 'package' }[item.kind] || 'file'
}

function ItemRow({ project, item, onShow }) {
  const format = formatOf(item.name)
  const viewable = item.exists && (format === 'glb' || format === 'mp4' || CAD.test(item.name || ''))
  return jsxs('div', {
    style: { display: 'flex', alignItems: 'center', gap: 8, padding: '6px 0', borderTop: '1px solid var(--ui-stroke-secondary)' },
    children: [
      jsx(Icon, { name: itemIcon(item) }),
      jsxs('div', { style: { display: 'flex', flexDirection: 'column', minWidth: 0, flex: '1 1 auto' },
        children: [jsx('div', { style: S.title, children: str(item.title, 80) || item.name }),
          jsx('div', { style: Object.assign({}, S.meta, { whiteSpace: 'normal' }),
            children: jsx(Spaced, { items: [item.name, sizeText(item.bytes), when(item.created), item.exists ? '' : 'no longer there'] }) }),
          item.summary ? jsx('div', { style: Object.assign({}, S.text, { fontSize: 11 }), children: str(item.summary, 400) }) : null] }),
      viewable ? jsx(Button, { label: format === 'mp4' ? 'Play' : format === 'glb' ? 'Turn it' : 'Details', icon: format === 'mp4' ? 'play' : 'eye',
        onClick: () => onShow(item) }) : null,
      jsx(Button, { label: '', icon: 'folder-opened', title: 'Show in its folder', disabled: !item.exists, onClick: () => revealPath(item.path) })
    ]
  })
}

function ItemView({ project, item }) {
  const format = formatOf(item.name)
  const [video, setVideo] = useState(null)
  const [verified, setVerified] = useState(null)
  const [error, setError] = useState('')
  const fetchItem = useCallback(() => rest('/item?' + query({ project, item: item.id }), { timeoutMs: 120000 }), [project, item.id])
  const load = useCallback(async () => {
    const got = await fetchItem()
    if (got && got.summary) setVerified(got.summary)
    return dataUrlBuffer(got.data_url)
  }, [fetchItem])
  useEffect(() => {
    let live = true
    if (format === 'mp4') fetchItem().then(g => live && setVideo(g.data_url), e => live && setError(errorText(e)))
    else if (format !== 'glb') fetchItem().then(g => live && setVerified(g.summary || {}), e => live && setError(errorText(e)))
    return () => {
      live = false
    }
  }, [format, fetchItem])
  if (format === 'mp4') {
    return jsx('div', { style: S.card, children: error ? jsx('div', { style: Object.assign({}, S.text, { padding: 12 }), children: error })
      : video ? jsx('video', { src: video, controls: true, style: { width: '100%', background: FRAME_BG, display: 'block' } })
      : jsx('div', { style: Object.assign({}, S.meta, { padding: 12 }), children: 'Opening the film…' }) })
  }
  return jsx(ExportCard, { name: item.name, path: item.path, format, verified, load: format === 'glb' ? load : null, project, height: 480 })
}

// ---------------------------------------------------------------------------- then and now, the evidence board

// a historical construct's periods as one segmented control: THEN, NOW and every dated period between
function Periods({ periods, current, disabled, onPick }) {
  return jsx('div', { role: 'group', 'aria-label': 'Period', style: { display: 'inline-flex', border: '1px solid var(--ui-stroke-secondary)', borderRadius: 6, overflow: 'hidden' },
    children: periods.map((p, i) => jsx('button', { type: 'button', disabled: !!disabled, 'aria-pressed': p.id === current, title: p.date ? p.label + ', ' + p.date : p.label,
      onClick: () => onPick(p.id),
      style: { height: 24, padding: '0 10px', fontSize: 12, border: 0, borderLeft: i ? '1px solid var(--ui-stroke-secondary)' : 0, cursor: disabled ? 'default' : 'pointer',
        background: p.id === current ? 'var(--ui-stroke-secondary)' : 'transparent', color: p.id === current ? 'var(--ui-text-primary)' : 'var(--ui-text-secondary)',
        whiteSpace: 'nowrap', opacity: disabled ? 0.45 : 1 }, children: p.label }, p.id)) })
}

// a background job the page started (/construct board, /construct explain), followed until it ends
async function followJob(sessionId, out, onNote) {
  const job = /job ([0-9a-f]{12})/.exec(out)
  if (!job) throw new Error(out.slice(0, 300) || 'no answer')
  for (let i = 0; i < 400; i++) {
    await sleep(2000)
    let st = ''
    try { st = await runCommand(sessionId, 'construct job ' + job[1]) } catch { continue }
    if (/ is running/.test(st)) { if (onNote && i % 5 === 4) onNote(); continue }
    if (/ failed/.test(st)) throw new Error(st.replace(/^Job [0-9a-f]+ failed:?\s*/, '').slice(0, 300) || 'it failed')
    return st
  }
  throw new Error('It is taking long: it appears here when it is done.')
}

// The evidence board in the large frame construct pages use: made on request, kept as a board build, its sources'
// links open in the browser. `build`: one board; none: the project's newest (or the offer to make one).
function BoardCard({ project, build, title, sessionId, height, loaderUrl, wide, whole, onExit }) {
  const [card, setCard] = useState(null)
  const [shown, setShown] = useState(build || null)
  const [none, setNone] = useState(false)
  const [making, setMaking] = useState('')
  const [error, setError] = useState('')
  const [full, setFull] = useState(false)   // grown in place (a Hermes without workspace tabs)
  const [rootRef, rootHeight] = useOwnHeight(!!whole)
  useEffect(() => {
    if (!full || !CTX) return undefined
    return CTX.addEventListener(window, 'keydown', e => { if (e.key === 'Escape') setFull(false) })
  }, [full])
  useEffect(() => {
    let live = true
    if (shown) return undefined
    const look = async () => {   // a board being made (with Open, or by an earlier Make) is waited for, never made twice
      let waited = false
      for (let i = 0; i < 400 && live; i++) {
        let h = null
        try { h = await rest('/history?' + query({ project })) } catch (err) { if (live) setError(errorText(err)); return }
        if (!live) return
        if (h && h.board && BUILD_ID.test(String(h.board.build))) { setMaking(''); setShown(h.board.build); return }
        if (!(h && h.board_making)) {
          if (i === 0 || waited) {   // one that ended unfollowed is published first (settle), then looked for again
            await runCommand(sessionId, 'construct settle').catch(() => '')
            const again = await rest('/history?' + query({ project })).catch(() => null)
            if (live && again && again.board && BUILD_ID.test(String(again.board.build))) { setMaking(''); setShown(again.board.build); return }
          }
          setMaking(''); setNone(true); return
        }
        setNone(true)
        waited = true
        setMaking('Making its evidence board from the files it brought: a minute or two with photographs…')
        await sleep(3000)
      }
    }
    look()
    return () => { live = false }
  }, [project, shown])
  const make = async () => {
    setError('')
    setMaking('Reading the dossier and drawing the board…')
    try {
      const out = await runCommand(sessionId, 'construct board ' + project)
      const b = /\(build (\d{8}-\d{6}-[0-9a-f]{4}), job/.exec(out)
      await followJob(sessionId, out, () => setMaking('Still drawing: a large dossier with photographs takes a minute or two…'))
      setNone(false)
      setCard(null)
      setShown(b ? b[1] : null)
    } catch (err) { setError(errorText(err)) } finally { setMaking('') }
  }
  const stale = !!(card && card.stale)
  const frameHeight = whole ? Math.max(240, rootHeight - 52) : full ? FULL_INLINE : height || 640
  const goWhole = () => {
    if (openWhole('board-' + project, 'Evidence board: ' + (title || (card && card.title) || project), close => jsx(BoardCard, {
      project, build: shown, title, sessionId, loaderUrl: shown === build ? loaderUrl : null, wide: true, whole: true, onExit: close }))) return
    setFull(true)
  }
  // in a project view the trail above names the construct: the head keeps to the board and its buttons
  const head = jsx(Head, { icon: 'checklist', title: 'Evidence board',
    meta: [wide ? null : title || (card && card.title) || project, card && card.created ? 'made ' + when(card.created) : null],
    children: [stale ? jsx('span', { style: Object.assign({}, S.chip, { color: 'var(--ui-text-warning, #e0a040)', borderColor: 'currentColor' }),
        title: 'The construct or its dossier changed after this board was made', children: 'older than the construct' }, 'stale') : null,
      shown || stale ? jsx(Button, { label: making ? 'Making…' : stale ? 'Make it again' : 'Make again', icon: 'refresh', disabled: !!making,
        title: 'Draw the board again from the construct and its dossier as they are now', onClick: make }, 'again') : null,
      whole ? (onExit ? jsx(Button, { label: 'Close', icon: 'close', title: 'Close this tab', onClick: onExit }, 'full') : null)
        : jsx(Button, { label: full ? 'Exit full screen' : 'Full screen', icon: full ? 'screen-normal' : 'screen-full', active: full, disabled: !shown,
          title: full ? 'Back (Esc)' : 'Open it large, in a tab of its own inside Hermes', onClick: () => (full ? setFull(false) : goWhole()) }, 'full'),
      jsx(Button, { label: 'Open in browser', icon: 'link-external', disabled: !(card && card.page), onClick: () => openPath(card.page),
        title: 'Open the board in your browser' }, 'open')] })
  const empty = jsxs('div', { style: { height: typeof frameHeight === 'number' ? Math.min(frameHeight, 360) : 360, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
    gap: 12, padding: 24, textAlign: 'center' }, children: [
      jsx('div', { style: { fontSize: 15, fontWeight: 600, color: 'var(--ui-text-primary)' }, children: 'No evidence board yet' }),
      jsx('div', { style: Object.assign({}, S.text, { maxWidth: 440 }), children: 'The board draws what this construct stands on: its sources as numbered balloons, its facts as dimensions, how each part is known as its line type' +
        ', and for a then and now its periods, photographs and the held-out check. It is made from the files already here; nothing is fetched.' }),
      making ? jsx('div', { style: { width: 260 }, children: jsx(BusyBar, {}) }) : jsx(Button, { label: 'Make the evidence board', icon: 'checklist', onClick: make }),
      making ? jsx('div', { style: S.meta, children: making }) : null,
      error ? jsx('div', { style: Object.assign({}, S.meta, { whiteSpace: 'normal' }), children: error }) : null] })
  return jsxs('div', {
    ref: rootRef,
    style: whole ? Object.assign({}, S.card, { height: '100%', borderRadius: 0, margin: 0, maxWidth: 'none',
      background: 'var(--ui-bg-chrome, var(--ui-bg-sidebar, #0b0b10))' }) : Object.assign({}, S.card, wide || full ? { maxWidth: 'none' } : {}),
    children: [head,
      making && shown ? jsxs('div', { style: Object.assign({}, S.bar, { borderTop: 0, borderBottom: '1px solid var(--ui-stroke-secondary)' }), children: [
        jsx('div', { style: Object.assign({}, S.meta, { flex: '1 1 auto' }), children: making }), jsx('div', { style: { width: 160 }, children: jsx(BusyBar, {}) })] }) : null,
      error && shown ? jsx('div', { style: Object.assign({}, S.meta, { padding: '6px 12px', whiteSpace: 'normal' }), children: error }) : null,
      shown ? jsx(PageFrame, { route: '/board?' + query({ project, build: shown }), kind: 'board', loaderUrl: shown === build ? loaderUrl : null,
        height: frameHeight, onCard: setCard }, shown)
        : none ? empty : jsx('div', { style: Object.assign({}, S.wait, { position: 'relative', height: 160, background: 'transparent' }), children: error || 'Opening…' })]
  })
}

// the report's own Markdown as type: its headings, lists and bold, nothing else (text only, never HTML)
function inline(text, key) {
  return String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/).filter(Boolean).map((t, i) =>
    /^\*\*[^*]+\*\*$/.test(t) ? jsx('strong', { style: { fontWeight: 600, color: 'var(--ui-text-primary)' }, children: t.slice(2, -2) }, key + i)
      : /^`[^`]+`$/.test(t) ? jsx('code', { style: { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: 11.5 }, children: t.slice(1, -1) }, key + i)
      : t)
}

function ReportText({ text }) {
  const out = []
  let list = null
  const flush = () => { if (list) { out.push(jsx('ul', { style: { margin: '4px 0 10px', paddingLeft: 18 }, children: list }, 'u' + out.length)); list = null } }
  String(text).split('\n').forEach((line, i) => {
    const h = /^(#{1,3})\s+(.*)$/.exec(line)
    const li = /^\s*[-*]\s+(.*)$/.exec(line)
    if (h) {
      flush()
      out.push(h[1].length === 1
        ? jsx('div', { style: { fontSize: 16, fontWeight: 600, color: 'var(--ui-text-primary)', margin: '0 0 10px' }, children: inline(h[2], 'h' + i) }, i)
        : jsx('div', { style: Object.assign({}, LABEL, { margin: '16px 0 6px' }), children: h[2] }, i))
    } else if (li) {
      (list = list || []).push(jsx('li', { style: { margin: '3px 0' }, children: inline(li[1], 'l' + i) }, i))
    } else if (/^\s+\S/.test(line) && list) {
      list.push(jsx('div', { style: { color: 'var(--ui-text-tertiary)', margin: '0 0 3px' }, children: inline(line.trim(), 'c' + i) }, i))
    } else if (line.trim()) {
      flush()
      out.push(jsx('p', { style: { margin: '0 0 6px' }, children: inline(line, 'p' + i) }, i))
    } else flush()
  })
  flush()
  return jsx('div', { style: { fontSize: 13, lineHeight: 1.55, color: 'var(--ui-text-secondary)', maxWidth: 720 }, children: out })
}

// a historical construct's report (`construct explain`), written on request and kept
function ReportPanel({ project, report, onDone }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const write = async () => {
    setError('')
    setBusy('Writing the report: each period\'s grade, the check, what survives, the open questions…')
    try {
      const out = await runCommand(null, 'construct explain ' + project)
      await followJob(null, out)
      onDone()
    } catch (err) { setError(errorText(err)) } finally { setBusy('') }
  }
  return jsxs('div', { style: { padding: '14px 16px' }, children: [
    jsxs('div', { style: { display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10, flexWrap: 'wrap' }, children: [
      jsx('div', { style: LABEL, children: 'Report' }),
      report ? jsx('div', { style: S.meta, children: 'written ' + when(report.created) }) : null,
      report && report.stale ? jsx('span', { style: Object.assign({}, S.chip, { color: 'var(--ui-text-warning, #e0a040)', borderColor: 'currentColor' }), children: 'older than the construct' }) : null,
      jsx('div', { style: S.grow }),
      jsx(Button, { label: busy ? 'Writing…' : report ? 'Write it again' : 'Write the report', icon: 'output', disabled: !!busy, onClick: write })] }),
    busy ? jsxs('div', { style: { display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 10 }, children: [jsx('div', { style: S.meta, children: busy }), jsx(BusyBar, {})] }) : null,
    error ? jsx('div', { style: Object.assign({}, S.meta, { whiteSpace: 'normal', marginBottom: 8 }), children: error }) : null,
    report ? jsx('div', { style: { maxHeight: 520, overflow: 'auto', paddingRight: 8 }, children: jsx(ReportText, { text: report.text }) })
      : busy ? null : jsx('div', { style: S.text, children: 'Not written yet. The report says how sure each period is, what survives, the check\'s result and the open questions, in plain words.' })] })
}

function CheckPanel({ check }) {
  const rows = [['Result', check.line], check.hypothesis ? ['Hypothesis', check.hypothesis] : null,
    typeof check.unmapped === 'number' && check.unmapped ? ['Not mapped', plural(check.unmapped, 'figure')] : null,
    check.why ? ['Why none', check.why] : null, check.file ? ['From', check.file] : null]
    .concat((check.others || []).map(o => [o.hypothesis ? 'Also, ' + o.hypothesis : 'Also', o.line]))
  return jsxs('div', { style: { padding: '14px 16px' }, children: [
    jsx('div', { style: Object.assign({}, LABEL, { marginBottom: 10 }), children: 'Independent check' }),
    jsx(Pairs, { rows }),
    jsx('div', { style: Object.assign({}, S.text, { marginTop: 10 }), children: check.state === 'reported'
      ? 'Figures held out of the build, compared with the construct after it was frozen, each within its band or not.'
      : check.state === 'sealed' ? 'The held-out figures stay sealed until the construct is frozen and calibrate is run.'
      : 'Nothing was held out of the build to check it against. Comparisons with the build\'s own figures are consistency checks, not validation.' })] })
}

// the project view's actions for a historical construct (and the board for a researched one)
function HistoryBar({ row, h, open, showing, onPick }) {
  const hist = row.history
  const pick = (kind, extra) => onPick(Object.assign({ kind }, extra || {}))
  const on = kind => open.kind === kind
  return jsxs('div', { style: { display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', margin: '0 0 12px' }, children: [
    hist ? jsx(Periods, { periods: hist.periods, current: open.kind === 'build' ? showing || open.period || hist.default : null,
      onPick: id => pick('build', { id: row.newest ? row.newest.build : null, period: id }) }) : null,
    hist ? jsx('div', { style: S.sep }) : null,
    jsx(Button, { label: 'Evidence board', icon: 'checklist', active: on('board'), onClick: () => pick('board'),
      title: row.board ? 'Its sources, facts and how each part is known' + (row.board.stale ? ' (older than the construct)' : '') : 'Make the evidence board' }),
    hist ? jsx(Button, { label: 'Check', icon: 'pass', active: on('check'), onClick: () => pick('check'),
      title: h && h.check ? h.check.line : 'The held-out check' }) : null,
    hist ? jsx(Button, { label: 'Report', icon: 'output', active: on('report'), onClick: () => pick('report'), title: 'The report in plain words' }) : null,
    hist && h && h.check ? jsx('div', { style: Object.assign({}, S.meta, { marginLeft: 4 }), children: h.check.line }) : null] })
}

// Where you are, and the way back: Constructs, then the project, then what is open in it. Every earlier step is a
// link; the arrow goes up one step. The same trail on every nested view of the Constructs and Worlds pages.
function Crumbs({ items }) {
  const up = items.length > 1 ? items[items.length - 2] : null
  return jsxs('nav', { 'aria-label': 'Where you are', style: { display: 'flex', alignItems: 'center', gap: 6, minWidth: 0, flexWrap: 'wrap' }, children: [
    up ? jsx(Button, { icon: 'arrow-left', title: 'Back to ' + up.label, onClick: up.onClick }, 'up') : null,
    ...items.flatMap((c, i) => {
      const last = i === items.length - 1
      return [i ? jsx('span', { 'aria-hidden': true, style: { color: 'var(--ui-text-tertiary)', display: 'inline-flex' }, children: jsx(Icon, { name: 'chevron-right' }) }, 's' + i) : null,
        last ? jsx('span', { 'aria-current': 'page', style: { fontSize: i ? 16 : 13, fontWeight: 600, color: 'var(--ui-text-primary)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 420 },
            children: c.label }, 'c' + i)
          : jsx('button', { type: 'button', onClick: c.onClick, title: 'Back to ' + c.label,
            style: { background: 'transparent', border: 0, padding: '2px 2px', cursor: 'pointer', fontSize: 13, color: 'var(--ui-text-secondary)',
              textDecoration: 'underline', textDecorationColor: 'var(--ui-stroke-secondary)', textUnderlineOffset: 3, whiteSpace: 'nowrap',
              maxWidth: 320, overflow: 'hidden', textOverflow: 'ellipsis' }, children: c.label }, 'c' + i)]
    })] })
}

const VIEW_NAMES = { board: 'Evidence board', check: 'Check', report: 'Report', made: 'How it was made', kit: 'Model kit' }

// One project: what is open (its newest build first; or the board, the check, the report, how it was made, a kit,
// a file) under a trail back to the page. `start`: the view to open first (a tile's info control: made; its Board).
function ProjectView({ row, onBack, backLabel, drop, start }) {
  const home = { kind: 'build', id: row.newest ? row.newest.build : null }
  const [open, setOpen] = useState(start ? { kind: start } : home)
  const [h, setH] = useState(null)   // a historical or researched construct's periods, check, report and board
  const [showing, setShowing] = useState(null)   // the period the construct's page shows now
  const [hTick, setHTick] = useState(0)
  useEffect(() => {
    let live = true
    if (!row.historical && !row.researched) return undefined
    rest('/history?' + query({ project: row.project })).then(r => live && setH(r), () => {})
    return () => { live = false }
  }, [row.project, row.historical, row.researched, hTick])
  const [onlyNewest, setOnlyNewest] = useState(false)   // older builds just removed (Keep only the newest)
  const [pruning, setPruning] = useState(false)
  const builds = onlyNewest && row.newest ? row.builds.filter(b => b.build === row.newest.build) : row.builds
  const prune = async () => {
    setPruning(true)
    try {
      const out = await runCommand(null, 'construct prune ' + row.project)
      notify('info', out.slice(0, 160))
      setOnlyNewest(true)
      if (row.newest) setOpen(home)
    } catch (err) { notify('info', errorText(err)) } finally { setPruning(false) }
  }
  const pick = (kind, id) => setOpen({ kind, id })
  let body = null
  let here = null   // the trail's last step, when something other than the newest build is open
  if (open.kind === 'build' && open.id) {
    const b = row.builds.find(x => x.build === open.id) || row.newest
    if (row.newest && b.build !== row.newest.build) here = 'Build of ' + when(b.created)
    body = jsx(ConstructCard, { project: row.project, build: b.build, title: b.title, parts: b.parts, sessionId: null, height: 560, drop,
      period: open.period || null, onPeriod: setShowing, extra: jsx('div', { style: S.meta, children: when(b.created) }) }, b.build)
  } else if (open.kind === 'board') {
    body = jsx(BoardCard, { project: row.project, title: row.title, height: 640, wide: true }, 'board')
  } else if (open.kind === 'check') {
    body = jsx('div', { style: S.card, children: h && h.check ? jsx(CheckPanel, { check: h.check }) : jsx('div', { style: Object.assign({}, S.meta, { padding: 16 }), children: 'Reading the check…' }) })
  } else if (open.kind === 'report') {
    body = jsx('div', { style: S.card, children: jsx(ReportPanel, { project: row.project, report: h && h.report, onDone: () => setHTick(t => t + 1) }) })
  } else if (open.kind === 'made') {
    body = jsx('div', { style: S.card, children: jsx(MetricsPanel, { project: row.project, onBoard: row.historical || row.researched ? () => pick('board') : null }) })
  } else if (open.kind === 'kit') {
    body = jsx(KitCard, { project: row.project, kit: open.id, height: 560 }, open.id)
  } else if (open.kind === 'item') {
    const item = row.items.find(x => x.id === open.id)
    if (item) { body = jsx(ItemView, { project: row.project, item }, item.id); here = str(item.title, 60) || item.name }
  }
  here = here || VIEW_NAMES[open.kind] || null
  const crumbs = [{ label: backLabel || 'Constructs', onClick: onBack }, { label: row.title, onClick: () => setOpen(home) }]
    .concat(here ? [{ label: here }] : [])
  const list = (label, children) => children.length ? jsxs('div', { style: { marginTop: 18 },
    children: [jsx('div', { style: Object.assign({}, S.meta, { textTransform: 'uppercase', letterSpacing: '.08em', marginBottom: 6 }), children: label }), ...children] }) : null
  return jsxs('div', {
    children: [
      jsxs('div', { style: { display: 'flex', alignItems: 'center', gap: 10, marginBottom: 8, flexWrap: 'wrap' },
        children: [jsx(Crumbs, { items: crumbs }), jsx('div', { style: S.grow }),
          jsx(Button, { label: 'How it was made', icon: 'info', active: open.kind === 'made', title: 'Mode, rounds, time, models; tokens and cost with your yes',
            onClick: () => setOpen(open.kind === 'made' ? home : { kind: 'made' }) })] }),
      jsxs('div', { style: { display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12, flexWrap: 'wrap' },
        children: [jsx('span', { style: S.chip, children: row.project }),
          ...historyBadges(row),
          jsx('div', { style: S.meta, children: jsx(Spaced, { items: ['started ' + when(row.created), 'last changed ' + when(row.updated)] }) }),
          row.changed_since ? jsx('span', { style: S.chip, title: 'The scene was changed after its newest build: build it again to see the change', children: 'scene changed since the last build' }) : null] }),
      row.historical || row.researched ? jsx(HistoryBar, { row, h, open, showing, onPick: setOpen }) : null,
      body,
      builds.length > 1 ? jsx('div', { style: { marginTop: 18, marginBottom: -12, display: 'flex', justifyContent: 'flex-end' },
        children: jsx(Button, { label: 'Keep only the newest', icon: 'trash', disabled: pruning,
          title: 'Remove the ' + (builds.length - 1) + ' older builds of this ' + (row.world ? 'world' : 'construct') + ' (its scene, colours and kits stay)',
          onClick: prune }) }) : null,
      list('Builds', builds.map(b => jsx('div', { style: { display: 'flex', alignItems: 'center', gap: 8, padding: '6px 0', borderTop: '1px solid var(--ui-stroke-secondary)' },
        children: [jsx(Icon, { name: 'symbol-structure' }),
          jsx('div', { style: Object.assign({}, S.text, { flex: '1 1 auto' }), children: jsx(Spaced, { items: [when(b.created), b.parts ? plural(b.parts, 'part') : '', b.preview ? 'a run still growing' : '',
            b.audit_ok === false ? 'audit has errors' : ''] }) }),
          jsx(Button, { label: 'Show', icon: 'eye', active: open.kind === 'build' && open.id === b.build, onClick: () => pick('build', b.build) })] }, b.build))),
      list('Model kits', row.kits.map(k => jsx('div', { style: { display: 'flex', alignItems: 'center', gap: 8, padding: '6px 0', borderTop: '1px solid var(--ui-stroke-secondary)' },
        children: [jsx(Icon, { name: 'extensions' }),
          jsx('div', { style: Object.assign({}, S.text, { flex: '1 1 auto' }), children: jsx(Spaced, { items: [when(k.created), plural(k.pieces || 0, 'piece'), plural(k.plates || 0, 'plate'), plural(k.steps || 0, 'step')] }) }),
          jsx(Button, { label: 'Step through', icon: 'eye', active: open.kind === 'kit' && open.id === k.kit, onClick: () => pick('kit', k.kit) })] }, k.kit))),
      list('Files', row.items.filter(i => i.kind !== 'kit').map(i => jsx(ItemRow, { project: row.project, item: i, onShow: x => pick('item', x.id) }, i.id)))
    ]
  })
}

// the card's exports, by what they are for: one menu instead of a button each
function ExportMenu({ disabled, world, onPick }) {
  const opt = (value, label) => jsx('option', { value, children: label }, value)
  return jsx('select', {
    value: '', disabled, title: 'Export a file: for Blender and game engines, Apple and Omniverse, or a 3D printer',
    onChange: e => { const v = e.target.value; e.target.value = ''; if (v) onPick(v) },
    style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)',
      background: 'transparent', color: 'var(--ui-text-secondary)', cursor: disabled ? 'default' : 'pointer', width: 110 },
    children: [opt('', 'Export…'),
      jsx('optgroup', { label: 'Blender, game engines, the web', children: [opt('glb', 'glTF (.glb): Blender, Unity, Unreal, Godot, three.js'),
        opt('godot', 'Godot game map (fixed body, joints, colliders)'), opt('fbx', 'FBX: Unity, Unreal, Maya (through Blender)'),
        opt('obj', 'OBJ (plain meshes)')] }, 'eng'),
      jsx('optgroup', { label: 'Apple, Omniverse, Houdini', children: [opt('usdz', 'USDZ: Reality Composer, Quick Look (through Blender)'),
        opt('usd', 'USD (through Blender)')] }, 'usd'),
      world ? null : jsx('optgroup', { label: '3D printing', children: [opt('stl', 'STL, sized to a desktop printer'), opt('3mf', '3MF')] }, 'print')]
  })
}

// the Constructs page's kinds, in order (the user's own groups come before them)
const ORDER = ['Worlds', 'Vehicles', 'Buildings', 'Machines and instruments', 'Objects', 'Living things', 'Simulations']

// a tile's other actions, in one menu so a tile keeps one row of buttons: rename, move to a group, archive
function MoreMenu({ row, groups, onRename, onNewGroup, onDelete, tidy, outLabel, groupWord }) {
  const choose = e => {
    const v = e.target.value
    e.target.value = ''
    if (v === 'rename') onRename()
    else if (v === 'archive') tidy(row.project, row.archived ? 'unarchive' : 'archive')
    else if (v === 'delete') onDelete()
    else if (v === 'new-group') onNewGroup()
    else if (v === 'kind') tidy(row.project, 'group', '-')
    else if (v.startsWith('g:')) tidy(row.project, 'group', v.slice(2))
  }
  const opt = (value, label, disabled) => jsx('option', { value, disabled: !!disabled, children: label }, value)
  return jsx('select', {
    value: '', onChange: choose, title: 'Rename, move to a ' + (groupWord || 'group') + ', archive or delete',
    style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)',
      background: 'transparent', color: 'var(--ui-text-secondary)', cursor: 'pointer', maxWidth: 120, minWidth: 64, flex: '0 1 auto' },
    children: [opt('', 'More…'), opt('rename', 'Rename'),
      opt('archive', row.archived ? 'Restore from the archive' : 'Archive (nothing is deleted)'),
      row.archived ? opt('delete', 'Delete for good…') : null,
      jsx('optgroup', { label: 'Move to', children: groups.filter(g => !(row.own_group && g === row.group)).map(g => opt('g:' + g, g))
        .concat([opt('new-group', 'A new ' + (groupWord || 'group') + '…')], row.own_group ? [opt('kind', outLabel || 'Back with its kind')] : []) }, 'mv')].filter(Boolean)
  })
}

// the last word before something archived is deleted: the tile's buttons become these two
function DeleteAsk({ row, onDelete, onCancel }) {
  return [jsx('span', { key: 'q', style: { fontSize: 12, color: 'var(--ui-text-secondary)' }, children: 'Delete ' + row.project + ' and its builds? This cannot be undone.' }),
    jsx(Button, { key: 'y', label: 'Delete for good', icon: 'trash', onClick: onDelete }),
    jsx(Button, { key: 'n', label: 'Keep it', icon: 'close', onClick: onCancel })]
}

function Projects({ focus }) {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState(focus || null)
  const [startView, setStartView] = useState(null)   // what a project opens on: its build, or (a tile's info, Board) made, board
  const [filter, setFilter] = useState('All')
  const thumbsAsked = useRef(false)
  const [renaming, setRenaming] = useState(null)
  const [deleting, setDeleting] = useState(null)   // the archived construct whose tile asks before deleting it
  const tidy = async (project, verb, title) => {
    setRenaming(null)
    setDeleting(null)
    try {
      const out = await runCommand(null, 'construct ' + verb + ' ' + project + (verb === 'rename' || verb === 'group' ? ' ' + String(title || '').trim().slice(0, verb === 'group' ? 40 : 120) : ''))
      notify('info', out.slice(0, 160))
    } catch (err) { notify('info', errorText(err)) }
    load()
  }
  const load = useCallback(() => {
    rest('/projects').then(
      r => {
        const list = Array.isArray(r && r.projects) ? r.projects.filter(p => SLUG.test(String(p.project))) : []
        setRows(list)
        setError('')
        // tiles without a still get one, a few at a time, in the gateway (no model turn)
        if (!thumbsAsked.current && list.some(p => (p.newest && !p.newest.has_thumb) || p.unbuilt)) {
          thumbsAsked.current = true
          const more = async () => {
            for (let i = 0; i < 12; i++) {
              let out = ''
              try { out = await runCommand(null, 'construct thumbs 4') } catch { return }
              const m = /^Made (\d+)/.exec(out)
              if (!m || m[1] === '0') return
              rest('/projects').then(x => setRows(Array.isArray(x && x.projects) ? x.projects.filter(p => SLUG.test(String(p.project))) : []), () => {})
            }
          }
          more()
        }
      },
      err => setError(listError(err))
    )
  }, [])
  useEffect(() => {
    load()
    if (!CTX) return undefined
    const offs = [CTX.onEvent('plugin.construct.job.progress', ev => ev && ev.payload && ev.payload.state === 'done' && load()),
      CTX.onEvent('plugin.construct.run.preview', ev => ev && ev.payload && ev.payload.final && load())]
    return () => offs.forEach(off => typeof off === 'function' && off())
  }, [load])
  useEffect(() => {
    if (focus) setOpen(focus)
  }, [focus])
  if (error) return jsx('div', { style: S.text, children: error })
  if (!rows) return jsx('div', { style: S.meta, children: 'Loading…' })
  const row = open && rows.find(r => r.project === open)
  if (row) return jsx(ProjectView, { row, start: startView, onBack: () => { setOpen(null); setStartView(null) } }, row.project + (startView || ''))
  if (!rows.length) {
    return jsxs('div', { style: { padding: '40px 0', textAlign: 'center', color: 'var(--ui-text-tertiary)', fontSize: 13 },
      children: [jsx('div', { style: { fontSize: 15, color: 'var(--ui-text-secondary)', marginBottom: 6 }, children: 'No constructs yet' }),
        jsx('div', { children: 'Ask Hermes for one ("Make a construct of a lighthouse"), or open one of these.' }),
        jsx('div', { style: { textAlign: 'left', marginTop: 24 }, children: jsx(Examples, { onOpen: project => { load(); setOpen(project) }, groups: ORDER.filter(g => g !== 'Worlds' && g !== 'Simulations') }) })] })
  }
  // the same name twice (two copies of an example) is told apart by its project id and its dates
  const titles = {}
  rows.forEach(r => (titles[r.title] = (titles[r.title] || 0) + 1))
  const allGroups = [...new Set(rows.filter(r => r.own_group && !r.world).map(r => r.group))].sort()
    .concat(ORDER.filter(g => g !== 'Worlds' && g !== 'Simulations'))
  const tile = r => {
    const n = r.newest
    const counts = [n && n.parts ? plural(n.parts, 'part') : null, r.builds.length ? plural(r.builds.length, 'build') : null,
      r.kits.length ? plural(r.kits.length, 'kit') : null,
      r.items.length ? plural(r.items.length, 'file') : null].filter(Boolean).join(', ')
    const typing = renaming && renaming.project === r.project ? renaming : null   // a new name or a new group being typed
    return jsx(Tile, {
      title: (r.favourite ? '★ ' : '') + r.title, badge: titles[r.title] > 1 ? r.project : r.world ? 'world' : null,
      // with the Historical filter on, a tile opens on its evidence board
      onOpen: () => { setStartView(filter === 'Historical' && (r.historical || r.researched) ? 'board' : null); setOpen(r.project) },
      badges: historyBadges(r),
      actions: deleting === r.project ? DeleteAsk({ row: r, onDelete: () => tidy(r.project, 'delete'), onCancel: () => setDeleting(null) })
        : typing ? [jsx('input', { key: 'n', autoFocus: true, defaultValue: typing.verb === 'rename' ? r.title : '',
          placeholder: typing.verb === 'group' ? 'A new group: Props, Client work…' : null, maxLength: typing.verb === 'group' ? 40 : 120,
          onKeyDown: e => { if (e.key === 'Enter') tidy(r.project, typing.verb, e.target.value); if (e.key === 'Escape') setRenaming(null) },
          style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)', background: 'transparent',
            color: 'var(--ui-text-primary)', width: '100%' } })]
        : [jsx(Button, { icon: r.favourite ? 'star-full' : 'star-empty', active: r.favourite, title: r.favourite ? 'Unstar' : 'Star: favourites come first',
            onClick: () => tidy(r.project, r.favourite ? 'unfavourite' : 'favourite') }, 'f'),
          jsx(Button, { icon: 'info', title: 'How it was made', onClick: () => { setStartView('made'); setOpen(r.project) } }, 'i'),
          r.historical || r.researched ? jsx(Button, { label: r.board ? 'Board' : 'Make board', icon: 'checklist',
            title: r.board ? 'Its evidence board: the sources, figures and how each part is known' + (r.board.stale ? ' (older than the construct)' : '')
              : 'No evidence board yet: open it to make one from the files the construct has',
            onClick: () => { setStartView('board'); setOpen(r.project) } }, 'b') : null,
          jsx(MoreMenu, { key: 'm', row: r, groups: allGroups, onRename: () => setRenaming({ project: r.project, verb: 'rename' }),
            onNewGroup: () => setRenaming({ project: r.project, verb: 'group' }), onDelete: () => setDeleting(r.project), tidy })],
      image: jsx(Img, { load: n && n.has_thumb ? () => rest('/thumb?' + query({ project: r.project, build: n.build })) : null, deps: [r.project, n && n.build, n && n.has_thumb] }),
      lines: [counts, 'last changed ' + when(r.updated), titles[r.title] > 1 ? null : r.project, r.changed_since ? 'scene changed since the last build' : null]
    }, r.project)
  }
  // sorted by kind: vehicles, buildings…, the user's own groups first; what was made for a world sits under that
  // world, folded
  const own = rows.filter(r => !r.in_world && !r.world && !r.archived)
  const favs = own.filter(r => r.favourite)
  const mine = [...new Set(rows.filter(r => r.own_group && !r.world).map(r => r.group))].sort()
  const order = mine.concat(ORDER.filter(g => !mine.includes(g)))
  const groups = [['Favourites', favs]].concat(order.map(g => [g, own.filter(r => !r.favourite && (r.group || 'Objects') === g)])).filter(([, list]) => list.length)
  const archived = rows.filter(r => r.archived && !r.world)
  const parts = {}
  rows.filter(r => r.in_world && !r.archived).forEach(r => (parts[r.in_world] = parts[r.in_world] || []).push(r))
  const head = (text, extra) => jsxs('div', { style: { display: 'flex', alignItems: 'center', gap: 8, margin: '18px 0 8px' }, children: [
    jsx('div', { style: Object.assign({}, S.meta, { textTransform: 'uppercase', letterSpacing: '.08em' }), children: text }), extra || null] })
  // the filter: every group, and Historical (constructs with periods, wherever they sit: in a world too)
  const historical = rows.filter(r => r.historical && !r.archived)
  const choices = ['All'].concat(groups.map(([g]) => g), historical.length ? ['Historical'] : [])
  const chosen = choices.includes(filter) ? filter : 'All'
  const shownGroups = chosen === 'All' ? groups : chosen === 'Historical' ? [['Historical', historical]] : groups.filter(([g]) => g === chosen)
  const filterBar = choices.length > 2 ? jsx('div', { role: 'tablist', 'aria-label': 'Show', style: { display: 'flex', flexWrap: 'wrap', gap: 6, margin: '4px 0 2px' },
    children: choices.map(c => jsx(Button, { label: c, active: c === chosen, title: c === 'Historical' ? 'Then and now: constructs with periods; each opens on its evidence board' : 'Show ' + c.toLowerCase(),
      onClick: () => setFilter(c) }, c)) }) : null
  const historicalNote = chosen === 'Historical' ? jsx('div', { style: Object.assign({}, S.text, { margin: '10px 0 0' }), children:
    'Each opens on its evidence board: what it stands on, source by source. Its periods, check and report are one click away there.' }) : null
  return jsxs('div', {
    children: [
      filterBar,
      historicalNote,
      ...shownGroups.map(([g, list]) => jsxs('div', { children: [head(g + ' (' + list.length + ')'), jsx('div', { style: GRID, children: list.map(tile) })] }, g)),
      ...(chosen !== 'All' ? [] : Object.keys(parts).sort().map(w => jsx(Folded, { title: 'Made for ' + w + ' (' + parts[w].length + ')', children: jsx('div', { style: GRID, children: parts[w].map(tile) }) }, 'w' + w))),
      chosen === 'All' && archived.length ? jsx(Folded, { title: 'Archived (' + archived.length + ')', children: jsx('div', { style: GRID, children: archived.map(tile) }) }, 'archived') : null,
      chosen === 'All' ? jsx(Folded, { title: 'Metrics', children: jsx(MetricsTable, { onOpen: setOpen }) }, 'metrics') : null,
      chosen === 'All' ? head('Shipped constructs to start from') : null,
      chosen === 'All' ? jsx(Examples, { onOpen: project => { load(); setOpen(project) }, groups: allGroups }) : null
    ]
  })
}

function Folded({ title, children }) {
  const [open, setOpen] = useState(false)
  return jsxs('div', { style: { marginTop: 18 }, children: [
    jsx(Button, { label: title, icon: open ? 'chevron-down' : 'chevron-right', onClick: () => setOpen(!open) }),
    open ? jsx('div', { style: { marginTop: 10 }, children }) : null] })
}

// a shipped construct straight into one of your groups (a game's props, a client's job): it becomes yours, then
// goes in the group
function ExampleMenu({ e, groups, busy, onAdd }) {
  const [typing, setTyping] = useState(false)
  if (typing) {
    return jsx('input', { autoFocus: true, placeholder: 'A new group: My game…', maxLength: 40,
      onKeyDown: ev => { if (ev.key === 'Enter' && ev.target.value.trim()) { setTyping(false); onAdd(e, ev.target.value.trim()) } if (ev.key === 'Escape') setTyping(false) },
      style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)', background: 'transparent',
        color: 'var(--ui-text-primary)', width: '100%' } })
  }
  const opt = (value, label) => jsx('option', { value, children: label }, value)
  return jsx('select', {
    value: '', disabled: busy, title: 'Make it yours, in one of your groups',
    onChange: ev => { const v = ev.target.value; ev.target.value = ''; if (v === 'new') setTyping(true); else if (v) onAdd(e, v.slice(2)) },
    style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)',
      background: 'transparent', color: 'var(--ui-text-secondary)', cursor: 'pointer', maxWidth: 120 },
    children: [opt('', 'Add to…'), jsx('optgroup', { label: 'Make it yours, in', children: groups.map(g => opt('g:' + g, g)).concat([opt('new', 'A new group…')]) }, 'g')]
  })
}

function Examples({ onOpen, groups }) {
  const [opening, setOpening] = useState(null)   // {name, note}
  const busyRef = useRef(false)   // one open at a time, from the first click (not only once the page re-renders)
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    rest('/examples').then(r => setRows(Array.isArray(r && r.examples) ? r.examples : []), err => setError(listError(err)))
  }, [])
  if (error) return jsx('div', { style: S.text, children: error })
  if (!rows) return jsx('div', { style: S.meta, children: 'Loading…' })
  // one Open at a time; its progress, then its outcome or its error, on its own card (an error frees the page)
  const busy = !!(opening && !opening.failed)
  const openShipped = async (e, again) => {
    if (busyRef.current) return
    busyRef.current = true
    const board = Array.isArray(e.periods) && e.periods.length > 1
    const note = text => setOpening({ name: e.name, note: text })
    note((again ? 'Making another copy' : 'Opening it') + (board ? ', its evidence board with it…' : '…'))
    try {
      const r = await openShippedThing('construct', e, again, note)
      if (r.ready) { setOpening(null); if (onOpen) onOpen(r.project); return }
      setOpening({ name: e.name, failed: true, note: 'Still building after ' + duration(OPEN_LONG_S) + ': it appears under Constructs when it is done.' })
    } catch (err) {
      setOpening({ name: e.name, failed: true, note: openError(err) })
    } finally {
      busyRef.current = false
    }
  }
  const addTo = async (e, group) => {   // made yours with no chat, then put in the group
    if (busyRef.current) return
    busyRef.current = true
    const note = text => setOpening({ name: e.name, note: text })
    note('Making it yours, in ' + group + '…')
    try {
      const o = await askOpen('construct', e.name, true, note)   // a copy of its own, in the group
      await runCommand(null, 'construct group ' + o.project + ' ' + group)
      if (o.job) await followOpen(o, note, 'A construct takes a minute or so, longer on a busy computer.')   // its first build, so its tile has a page
      setOpening(null)
      notify('info', e.title + ' is yours, in ' + group + '.')
      if (onOpen) onOpen(null)
    } catch (err) {
      setOpening({ name: e.name, failed: true, note: openError(err) })
    } finally {
      busyRef.current = false
    }
  }
  const start = (e, how) => startChat(how === 'show'
    ? 'Show me the "' + e.title + '" construct: start a project from the example ' + e.name + ' with construct_start, build it with construct_build and put it in your reply; then tell me in a few lines what it shows and how each part is known (construct_inspect).'
    : 'Start a new construct from the example ' + e.name + ' ("' + e.title + '") with construct_start, build and show it, then ask me what I want to change: we will make it mine.')
  return jsxs('div', {
    children: [jsx('div', { style: Object.assign({}, S.text, { marginBottom: 12 }), children: 'Finished constructs that ship with the plugin, by kind. Open makes one yours and shows it here, with no chat; Explain in a chat has Hermes walk you through it.' }),
      ...KINDS.map(k => [k, rows.filter(e => (KINDS.includes(e.group) ? e.group : CATEGORY_KIND[e.category] || 'Objects') === k)]).filter(([, l]) => l.length).map(([k, list]) => jsxs('div', { children: [
        jsx('div', { style: Object.assign({}, S.meta, { textTransform: 'uppercase', letterSpacing: '.08em', margin: '14px 0 8px' }), children: k }),
        jsx('div', { style: GRID, children: list.map(e => jsx(Tile, {
        title: e.title, onOpen: busy ? null : () => openShipped(e),
        badge: opening && opening.name === e.name ? (opening.failed ? 'not opened' : 'opening') : null,
        // a shipped then and now: marked as the gallery marks yours; opened, its evidence board is one click away
        badges: Array.isArray(e.periods) && e.periods.length > 1 ? [jsx('span', { style: Object.assign({}, S.chip, { color: 'var(--ui-text-primary)', borderColor: 'var(--ui-text-tertiary)' }),
          title: e.periods.join(', '), children: 'Then & Now' }, 'tn')] : null,
        image: jsx(Img, { load: e.has_thumb ? () => rest('/example-thumb?' + query({ name: e.name })) : null, deps: [e.name] }),
        lines: [plural(e.parts || 0, 'part') + (e.original ? ', original design' : '') + (e.made ? ', ' + str(e.made, 60) : ''),
          opening && opening.name === e.name ? opening.note : str(e.use, 120) || str(e.line, 170)],
        actions: [jsx(Button, { label: e.yours && e.yours.length ? 'Open yours' : 'Open', icon: 'eye', disabled: busy,
          title: e.yours && e.yours.length ? 'Your copy of it, here: no chat, no model' : 'Make it yours and look at it here: no chat, no model',
          onClick: () => openShipped(e) }, 'o'),
          e.yours && e.yours.length ? jsx(Button, { label: 'Another copy', icon: 'copy', disabled: busy, title: 'A new copy of the shipped construct, beside yours',
            onClick: () => openShipped(e, true) }, 'n') : null,
          groups ? jsx(ExampleMenu, { key: 'g', e, groups, busy, onAdd: addTo }) : null,
          jsx(Button, { label: 'Explain', icon: 'comment', title: 'Explain it in a chat', onClick: () => start(e, 'show') }, 's')]
      }, e.name)) })] }, k))]
  })
}

// Worlds: your worlds (each live, to arrange by hand) and the worlds the plugin ships, to start from
// A shipped world being opened from the Worlds page, by its name: one at a time per world, followed until its build
// is on the page even when the user leaves the page meanwhile (the next visit finds it built and opens it).
const OPENS = {}
const openListeners = new Set()
function setWorldOpen(name, value) {
  if (value) OPENS[name] = value
  else delete OPENS[name]
  openListeners.forEach(fn => fn())
}

async function openShippedWorld(w, again) {
  const was = OPENS[w.name]
  if (was && was.state !== 'failed') return   // already on its way: a second click changes nothing
  const base = { name: w.name, title: w.title }
  const note = (state, text) => setWorldOpen(w.name, Object.assign({}, base, { state, note: text }))
  note('starting', again ? 'Making another copy of "' + w.title + '"…' : 'Opening "' + w.title + '"…')
  try {
    // its progress on the way, honestly: asking, building (how long so far), putting it on the page
    const r = await openShippedThing('world', w, again, text => note(/^Building|^Built/.test(text) ? 'building' : 'starting', text))
    if (r.ready) { setWorldOpen(w.name, Object.assign({}, base, { state: 'ready', project: r.project })); return }
    throw said('Still building after ' + duration(OPEN_LONG_S) + ': it appears in Your worlds when it is done.')
  } catch (err) {
    setWorldOpen(w.name, Object.assign({}, base, { state: 'failed', note: openError(err) }))
  }
}

function useOpens() {
  const [, setTick] = useState(0)
  useEffect(() => {
    const fn = () => setTick(t => t + 1)
    openListeners.add(fn)
    return () => openListeners.delete(fn)
  }, [])
  return OPENS
}

let settled = false   // builds that ended with no page following them are published once per page load

function Worlds({ focus, drop }) {
  const [mine, setMine] = useState(null)
  const [shipped, setShipped] = useState(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState(focus || null)
  const opens = useOpens()
  const [renaming, setRenaming] = useState(null)   // {project, verb: rename | group}
  const [deleting, setDeleting] = useState(null)
  const load = useCallback(() => {
    rest('/projects').then(r => setMine((Array.isArray(r && r.projects) ? r.projects : []).filter(p => p.world && SLUG.test(String(p.project)))),
      err => setError(listError(err)))
    rest('/example-worlds').then(r => setShipped(Array.isArray(r && r.worlds) ? r.worlds : []), err => setError(listError(err)))
  }, [])
  const tidy = async (project, verb, title) => {   // the same marks as the Constructs page: a favourite, a name, a folder, the archive
    setRenaming(null)
    setDeleting(null)
    try {
      const out = await runCommand(null, 'construct ' + verb + ' ' + project + (verb === 'rename' || verb === 'group' ? ' ' + String(title || '').trim().slice(0, verb === 'group' ? 40 : 120) : ''))
      notify('info', out.slice(0, 160))
    } catch (err) { notify('info', errorText(err)) }
    load()
  }
  useEffect(() => {
    load()
    if (!CTX) return undefined
    const off = CTX.onEvent('plugin.construct.job.progress', ev => ev && ev.payload && ev.payload.state === 'done' && load())
    return () => typeof off === 'function' && off()
  }, [load])
  useEffect(() => {   // the first look: builds that ended unfollowed are published, then the lists are read again
    if (settled) return
    settled = true
    runCommand(null, 'construct settle').then(out => { if (!/^Settled 0 /.test(out)) load() }, () => {})
  }, [load])
  useEffect(() => {   // a world now built: shown in Your worlds and opened in its project view
    const done = Object.values(opens).find(o => o.state === 'ready')
    if (!done) return
    setWorldOpen(done.name, null)
    // never a silent nothing: a world the list does not show (yet) says so on its card
    const missed = text => setWorldOpen(done.name, { name: done.name, title: done.title, state: 'failed', note: text })
    rest('/projects').then(r => {
      const list = (Array.isArray(r && r.projects) ? r.projects : []).filter(p => p.world && SLUG.test(String(p.project)))
      setMine(list)
      if (list.some(p => p.project === done.project)) setOpen(done.project)
      else missed('It was built as "' + done.project + '", but the list of your worlds does not show it: open it from Constructs.')
      rest('/example-worlds').then(x => setShipped(Array.isArray(x && x.worlds) ? x.worlds : []), () => {})
    }, err => missed(listError(err)))
  })
  if (error) return jsx('div', { style: S.text, children: error })
  if (!mine || !shipped) return jsx('div', { style: S.meta, children: 'Loading…' })
  const row = open && mine.find(r => r.project === open)
  if (row) return jsx(ProjectView, { row, onBack: () => { setOpen(null); load() }, backLabel: 'Worlds', drop: open === focus ? drop : null }, row.project)
  const start = (w, how) => startChat(how === 'show'
    ? 'Show me the example world "' + w.title + '": make it with construct_world (op new, example ' + w.name + '), put it in your reply, then tell me in a few lines what it holds and how each construct is known.'
    : 'Start a world of my own from the example world ' + w.name + ' ("' + w.title + '") with construct_world (op new, example ' + w.name + '), show it, then ask me what to place, move or remove.')
  const head = (text) => jsx('div', { style: Object.assign({}, S.meta, { textTransform: 'uppercase', letterSpacing: '.08em', margin: '4px 0 8px' }), children: text })
  // the user's own folders first (none until made), then the rest; favourites first in each; archived worlds folded
  // away, deleted only from there and only when asked twice
  const byFav = (a, b) => (b.favourite ? 1 : 0) - (a.favourite ? 1 : 0)
  const kept = mine.filter(r => !r.archived).sort(byFav)
  const put = mine.filter(r => r.archived)
  const folders = [...new Set(mine.filter(r => r.own_group).map(r => r.group))].sort()
  const loose = kept.filter(r => !r.own_group)
  const worldTile = r => {
    const n = r.newest
    const typing = renaming && renaming.project === r.project ? renaming : null
    return jsx(Tile, {
      title: (r.favourite ? '★ ' : '') + r.title, onOpen: () => setOpen(r.project),
      image: jsx(Img, { load: n && n.has_thumb ? () => rest('/thumb?' + query({ project: r.project, build: n.build })) : null, deps: [r.project, n && n.build] }),
      lines: [[n && n.placements ? plural(n.placements, 'construct') : null, n && n.parts ? plural(n.parts, 'part') : null].filter(Boolean).join(', '),
        'last changed ' + when(r.updated), r.project],
      actions: deleting === r.project ? DeleteAsk({ row: r, onDelete: () => tidy(r.project, 'delete'), onCancel: () => setDeleting(null) })
        : typing ? [jsx('input', { key: 'n', autoFocus: true, defaultValue: typing.verb === 'rename' ? r.title : '',
          placeholder: typing.verb === 'group' ? 'A new folder: My game, Client work…' : null, maxLength: typing.verb === 'group' ? 40 : 120,
          onKeyDown: e => { if (e.key === 'Enter') tidy(r.project, typing.verb, e.target.value); if (e.key === 'Escape') setRenaming(null) },
          style: { font: 'inherit', fontSize: 12, padding: '3px 6px', borderRadius: 6, border: '1px solid var(--ui-stroke-secondary)', background: 'transparent',
            color: 'var(--ui-text-primary)', width: '100%' } })]
        : [jsx(Button, { label: r.favourite ? 'Unstar' : 'Star', icon: r.favourite ? 'star-full' : 'star-empty', title: 'Favourites come first',
            onClick: () => tidy(r.project, r.favourite ? 'unfavourite' : 'favourite') }, 'f'),
          jsx(MoreMenu, { key: 'm', row: r, groups: folders, groupWord: 'folder', outLabel: 'Out of its folder',
            onRename: () => setRenaming({ project: r.project, verb: 'rename' }), onNewGroup: () => setRenaming({ project: r.project, verb: 'group' }),
            onDelete: () => setDeleting(r.project), tidy })]
    }, r.project)
  }
  return jsxs('div', {
    children: [
      jsx('div', { style: Object.assign({}, S.text, { marginBottom: 12 }), children: 'A world places whole constructs together: your things in your house, a street of buildings, a game map. Ask Hermes to place them, or open a world and arrange it yourself: Arrange, then drag.' }),
      jsxs('div', { style: { display: 'flex', gap: 8, marginBottom: 16, flexWrap: 'wrap' }, children: [
        jsx(Button, { label: 'Make a world', icon: 'add', onClick: () => startChat('I want to make a world with Construct. Ask me what it should hold (my own constructs, the ones the plugin ships, the gallery) and where; then make it with construct_world, check it and show it.') }),
        jsx(Button, { label: 'A world from a picture', icon: 'file-media', onClick: () => startChat('I will attach a picture of a place. Make a Construct world from it: say what is in the picture, use the constructs that exist (mine, the shipped ones, the gallery), make the ones that are missing, place them at real sizes with construct_world and show the world.') })] }),
      ...Object.values(opens).filter(o => o.state !== 'ready').map(o => jsxs('div', { role: 'status', 'aria-live': 'polite',
        style: Object.assign({}, S.card, { maxWidth: 'none', boxSizing: 'border-box', padding: '12px 14px', marginBottom: 16, gap: 8,
          borderColor: o.state === 'failed' ? 'var(--ui-text-warning, #e0a040)' : 'var(--ui-accent, var(--ui-stroke-secondary))' }), children: [
          jsxs('div', { style: { display: 'flex', alignItems: 'center', gap: 10 }, children: [
            jsx(Icon, { name: o.state === 'failed' ? 'warning' : 'globe' }),
            jsx('div', { style: { fontSize: 13, fontWeight: 600, color: 'var(--ui-text-primary)' },
              children: o.state === 'failed' ? 'Could not open "' + o.title + '"' : o.state === 'starting' ? 'Opening "' + o.title + '"' : 'Building "' + o.title + '"' }),
            jsx('div', { style: S.grow }),
            o.state === 'failed' ? jsx(Button, { label: 'Dismiss', icon: 'close', onClick: () => setWorldOpen(o.name, null) }) : null] }),
          jsx('div', { style: S.text, children: o.note }),
          o.state === 'failed' ? null : jsx(BusyBar, {})] }, 'open-' + o.name)),
      head('Your worlds'),
      ...folders.map(f => {
        const list = kept.filter(r => r.own_group && r.group === f)
        return list.length ? jsxs('div', { style: { marginBottom: 14 }, children: [
          jsx('div', { style: Object.assign({}, S.meta, { margin: '2px 0 8px' }), children: f + ' (' + list.length + ')' }),
          jsx('div', { style: GRID, children: list.map(worldTile) })] }, 'f' + f) : null
      }),
      loose.length ? jsxs('div', { children: [
          folders.length ? jsx('div', { style: Object.assign({}, S.meta, { margin: '2px 0 8px' }), children: 'Not in a folder (' + loose.length + ')' }) : null,
          jsx('div', { style: GRID, children: loose.map(worldTile) })] }, 'loose')
        : kept.length ? null : jsx('div', { style: Object.assign({}, S.meta, { marginBottom: 8 }), children: 'None yet: start from one below, or make one.' }),
      put.length ? jsx(Folded, { title: 'Archived (' + put.length + ')', children: jsx('div', { style: GRID, children: put.map(worldTile) }) }, 'archived') : null,
      jsx('div', { style: { height: 18 } }),
      head('Worlds to start from'),
      jsx('div', { style: GRID, children: shipped.map(w => {
        const o = opens[w.name]
        const busy = !!(o && o.state !== 'failed')
        const yours = Array.isArray(w.yours) ? w.yours : []
        return jsx(Tile, {
          title: w.title, onOpen: busy ? null : () => openShippedWorld(w),
          badge: busy ? (o.state === 'building' ? 'building' : 'opening') : o ? 'not opened' : null,
          image: jsx(Img, { load: w.has_thumb ? () => rest('/example-world-thumb?' + query({ name: w.name })) : null, deps: [w.name] }),
          // its Open's progress, then its error, on its own card (the status above may be scrolled out of sight)
          lines: [plural(w.placements || 0, 'construct') + (yours.length ? ', yours: ' + plural(yours.length, 'copy').replace('copys', 'copies') : ''),
            o && o.state !== 'ready' ? o.note : str(w.summary, 170)],
          actions: [jsx(Button, { label: busy ? 'Opening…' : yours.length ? 'Open yours' : 'Open', icon: 'eye', disabled: busy,
              title: yours.length ? 'Your copy of it, here (no chat, no model)' : 'Make it yours and show it here (no chat, no model)', onClick: () => openShippedWorld(w) }, 'o'),
            yours.length ? jsx(Button, { label: 'Another copy', icon: 'copy', disabled: busy, title: 'A new copy of the shipped world, beside yours',
              onClick: () => openShippedWorld(w, true) }, 'n') : null,
            jsx(Button, { label: 'Explain in a chat', icon: 'comment', onClick: () => start(w, 'show') }, 's')]
        }, w.name)
      }) })
    ]
  })
}

function Learn() {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    rest('/tutorials').then(r => setRows(Array.isArray(r && r.tutorials) ? r.tutorials : []), err => setError(listError(err)))
  }, [])
  if (error) return jsx('div', { style: S.text, children: error })
  if (!rows) return jsx('div', { style: S.meta, children: 'Loading…' })
  const groups = []
  rows.forEach(t => {
    let g = groups.find(x => x.name === t.group)
    if (!g) groups.push((g = { name: t.group, items: [] }))
    g.items.push(t)
  })
  return jsxs('div', {
    children: [jsx('div', { style: Object.assign({}, S.text, { marginBottom: 12 }), children: 'Each tutorial opens a new chat where Hermes teaches it step by step with the Construct tools, waiting for you between steps. They work from the command line too: /construct learn.' }),
      ...groups.map(g => jsxs('div', { style: { marginBottom: 20 }, children: [
        jsx('div', { style: Object.assign({}, S.meta, { textTransform: 'uppercase', letterSpacing: '.08em', marginBottom: 8 }), children: g.name }),
        jsx('div', { style: GRID, children: g.items.map(t => jsx(Tile, {
          title: t.title, badge: t.status === 'placeholder' ? 'soon' : null,
          image: null, lines: [str(t.summary, 200), [t.time, t.needs.length ? 'needs ' + t.needs.join(', ') : ''].filter(Boolean).join(', ')],
          actions: [jsx(Button, { label: 'Start', icon: 'play', disabled: t.status === 'placeholder', onClick: () => startChat(t.prompt) }, 's')]
        }, t.id)) })] }, g.name))]
  })
}

function Hub() {
  const [tab, setTab] = useState(pending.tab === 'examples' ? 'constructs' : pending.tab || 'constructs')
  const [focus, setFocus] = useState(pending.project)
  const [drop, setDrop] = useState(pending.drop)
  useEffect(() => {
    const fn = () => {
      if (pending.tab) setTab(pending.tab === 'examples' ? 'constructs' : pending.tab)
      if (pending.project) setFocus(pending.project)
      setDrop(pending.drop)
      pending = { tab: null, project: null, drop: null }
    }
    fn()
    hubListeners.add(fn)
    return () => hubListeners.delete(fn)
  }, [])
  const tabs = [['constructs', 'Constructs', 'symbol-structure'], ['worlds', 'Worlds', 'globe'], ['learn', 'Learn', 'mortar-board']]
  const [visit, setVisit] = useState(0)   // a tab clicked again goes back to its page from whatever was open in it
  return jsxs('div', {
    style: { height: '100%', overflow: 'auto', padding: '0 24px 20px', boxSizing: 'border-box' },
    children: [
      // the tabs stay in view, above whatever is open
      jsxs('div', { style: { position: 'sticky', top: 0, zIndex: 50, display: 'flex', alignItems: 'center', gap: 8, padding: '20px 0 12px', marginBottom: 4, flexWrap: 'wrap',
        background: 'var(--ui-bg-chrome, var(--ui-bg-sidebar, #0b0b10))', borderBottom: '1px solid var(--ui-stroke-secondary)' },
        children: [jsx('div', { style: { fontSize: 18, fontWeight: 600, color: 'var(--ui-text-primary)', marginRight: 10 }, children: 'Construct' }),
          ...tabs.map(t => jsx(Button, { label: t[1], icon: t[2], active: tab === t[0], onClick: () => { setTab(t[0]); setFocus(null); setDrop(null); setVisit(v => v + 1) } }, t[0]))] }),
      jsx('div', { style: { height: 12 } }),
      tab === 'learn' ? jsx(Learn, {}, 'l' + visit)
        : tab === 'worlds' ? jsx(Worlds, { focus, drop }, (focus || '') + (drop ? drop.job : '') + 'w' + visit) : jsx(Projects, { focus }, 'p' + visit)
    ]
  })
}

// ---------------------------------------------------------------------------- job progress in the status bar

const jobs = new Map()
const listeners = new Set()

function setJob(payload) {
  if (!payload || typeof payload !== 'object' || typeof payload.job_id !== 'string' || !/^[0-9a-f]{12}$/.test(payload.job_id)) return
  const job = {
    id: payload.job_id, label: typeof payload.label === 'string' ? payload.label.slice(0, 80) : 'construct job',
    state: ['running', 'done', 'failed'].includes(payload.state) ? payload.state : 'running',
    percent: typeof payload.percent === 'number' && isFinite(payload.percent) ? Math.max(0, Math.min(100, payload.percent)) : null
  }
  jobs.set(job.id, job)
  if (job.state !== 'running' && CTX) {
    CTX.setTimeout(() => {
      jobs.delete(job.id)
      listeners.forEach(fn => fn())
    }, 8000)
  }
  listeners.forEach(fn => fn())
}

function JobsChip() {
  const [, tick] = useState(0)
  useEffect(() => {
    const fn = () => tick(n => n + 1)
    listeners.add(fn)
    return () => listeners.delete(fn)
  }, [])
  const list = Array.from(jobs.values())
  if (!list.length) return null
  const job = list[list.length - 1]
  const text = job.state === 'running'
    ? (job.percent === null ? job.label : job.label + ' ' + job.percent + '%')
    : job.label + (job.state === 'done' ? ' finished' : ' failed')
  return jsxs('button', {
    type: 'button', title: list.map(j => j.label + ': ' + j.state).join('\n'),
    onClick: () => openHub('constructs'),
    style: { display: 'inline-flex', alignItems: 'center', gap: 5, padding: '0 6px', fontSize: 11, background: 'transparent',
      border: 0, cursor: 'pointer', color: job.state === 'failed' ? 'var(--ui-text-secondary)' : 'var(--ui-text-tertiary)' },
    children: [jsx(Icon, { name: job.state === 'running' ? 'loading' : 'symbol-structure' }),
      jsx('span', { children: text + (list.length > 1 ? ' (+' + (list.length - 1) + ')' : '') })]
  })
}

// ---------------------------------------------------------------------------- registration

const MEDIA_TOOLS = ['construct_build', 'construct_job', 'construct_export', 'construct_command', 'construct_world',
  'construct_netlogo_run', 'construct_netlogo_draw', 'construct_inspect']

export default {
  id: ID,
  name: 'Construct',
  register(ctx) {
    CTX = ctx
    const parts = []
    if (typeof sdk.TOOL_MEDIA_RENDERER_AREA === 'string') {
      parts.push({ id: 'live', area: sdk.TOOL_MEDIA_RENDERER_AREA, data: { tools: MEDIA_TOOLS, render: props => jsx(ToolMedia, props) } })
    }
    if (typeof sdk.ROUTES_AREA === 'string' && typeof sdk.SIDEBAR_NAV_AREA === 'string') {
      parts.push({ id: 'hub', area: sdk.ROUTES_AREA, data: { path: HUB }, render: () => jsx(Hub, {}) })
      parts.push({ id: 'hub-nav', area: sdk.SIDEBAR_NAV_AREA, data: { path: HUB, label: 'Constructs', codicon: 'symbol-structure' } })
    }
    if (typeof sdk.PALETTE_AREA === 'string') {
      parts.push({ id: 'open-hub', area: sdk.PALETTE_AREA,
        data: { id: 'construct.open', label: 'Construct: Open the Constructs page', keywords: ['construct', 'hologram', 'gallery', 'projects'], run: () => openHub('constructs') } })
      parts.push({ id: 'open-examples', area: sdk.PALETTE_AREA,
        data: { id: 'construct.examples', label: 'Construct: Start from an example', keywords: ['construct', 'example', 'start'], run: () => openHub('examples') } })
      parts.push({ id: 'open-worlds', area: sdk.PALETTE_AREA,
        data: { id: 'construct.worlds', label: 'Construct: Worlds', keywords: ['construct', 'world', 'scene', 'arrange', 'map'], run: () => openHub('worlds') } })
      parts.push({ id: 'open-learn', area: sdk.PALETTE_AREA,
        data: { id: 'construct.learn', label: 'Construct: Learn (tutorials)', keywords: ['construct', 'tutorial', 'learn', 'netlogo'], run: () => openHub('learn') } })
    }
    if (sdk.STATUSBAR_AREAS && typeof sdk.STATUSBAR_AREAS.right === 'string') {
      parts.push({ id: 'jobs', area: sdk.STATUSBAR_AREAS.right, order: 140, render: () => jsx(JobsChip, {}) })
    }
    if (parts.length) ctx.registerMany(parts)
    ctx.onEvent('plugin.construct.job.progress', ev => setJob(ev && ev.payload))
    // /construct open <project> (a slash command the user typed) opens it on the Constructs page
    ctx.onEvent('plugin.construct.open', ev => {
      const p = ev && ev.payload
      if (p && SLUG.test(String(p.project || ''))) openHub('constructs', p.project)
    })
    ctx.onDispose(() => {
      jobs.clear()
      listeners.clear()
      hubListeners.clear()
      live3d.clear()
      CTX = null
    })
  }
}
