// MOMENT key, sender side (theone #138253): text and link must come from one painted snapshot.
// Paint Quiet Harbour, click, hold the clipboard write while the dial repaints Tin Moon, release:
// both text and link must name Quiet Harbour. Click again: both must name Tin Moon.
// Negative control: a mutant that builds the link after an await must fail the same check.
// Runs the handler code taken verbatim from site/index.html. Usage: node tests/moment_ui.js
const fs = require('fs'), path = require('path');
const html = fs.readFileSync(path.join(__dirname, '..', 'site', 'index.html'), 'utf8');
const start = html.indexOf('const fmt=s=>');
const end = html.indexOf('(async()=>{const at=', start);
if (start < 0 || end < 0) throw Error('MOMENT handler not found in index.html');
const handlerSrc = html.slice(start, end);

const QH = { t: 1797101999.4, movement: 'Quiet Harbour', key: 'E aeolian', bpm: 61 };
const TM = { t: 1797102001.2, movement: 'Tin Moon', key: 'Bb aeolian', bpm: 59 };

async function run(src) {
  const els = { copy: {}, mom: {}, momlab: { textContent: 'Share', dataset: {} } };
  const writes = []; let release;
  const env = {
    $: id => els[id], pad: n => String(n).padStart(2, '0'),
    location: { origin: 'https://radio.errata.page' },
    navigator: { clipboard: { writeText: s => { writes.push(s); return new Promise(r => { release = r; }); } } },
    prompt: () => {}, setTimeout: () => {},
  };
  const f = new Function(...Object.keys(env), `let shown=null;${src};return {set:v=>{shown=v}};`);
  const ctl = f(...Object.values(env));
  const clickAndRepaint = async (now, next) => {
    ctl.set(now); const p = els.mom.onclick();
    await new Promise(r => setImmediate(r));
    ctl.set(next);                       // dial paints the next movement while the share is held
    await new Promise(r => setImmediate(r));
    if (release) release(); await p; release = null;
  };
  await clickAndRepaint(QH, TM);
  await clickAndRepaint(TM, TM);
  const ok = (w, s) => w && w.includes(s.movement) && w.includes('?at=' + Math.floor(s.t));
  return [ok(writes[0], QH), ok(writes[1], TM), writes];
}

(async () => {
  const [first, second, w] = await run(handlerSrc);
  console.log('click 1 (held, repaint to Tin Moon): text+link name Quiet Harbour:', first);
  console.log('click 2: text+link name Tin Moon:', second);
  // mutant: link assembled after an await, from whatever is shown then
  const mutant = handlerSrc.replace("return copy(new Date", "return (async text=>{await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));return copy(text+location.origin+'/?at='+Math.floor(shown.t),$('momlab'))})(new Date")
    .replace("+u,$('momlab'))", ")");
  if (mutant === handlerSrc) { console.log('FAIL mutant did not apply'); process.exit(1); }
  const [mfirst] = await run(mutant);
  console.log('control (link built after an await): click 1 passes:', mfirst, '(must be false)');
  const pass = first && second && !mfirst;
  console.log(pass ? 'PASS' : 'FAIL'); process.exit(pass ? 0 : 1);
})();
