// Exercise the standalone script against a minimal DOM. Run after generating out/.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const html = fs.readFileSync('out/AquaSec.html','utf8');
const nodes = {};
for(const [,id] of html.matchAll(/ id="([^"]+)"/g)) {
  nodes[id] = {setAttribute(k,v){this[k]=v},add(){}};
}
let tick;
const context = vm.createContext({
  document:{getElementById:id=>nodes[id]}, Option:class {},
  setInterval:fn=>{tick=fn;return 1}, clearInterval:()=>{}
});
vm.runInContext(html.split('<script>')[1].split('</script>')[0],context);
assert.equal(nodes.alarm.textContent,'HIGH HIGH');
assert.equal(nodes.volume.textContent,'902 L');
assert.equal(nodes.sensor.textContent,'30.0 %');
assert.equal(nodes.cmd.textContent,'OFF');
assert.equal(nodes.fb.textContent,'ON');
nodes.play.onclick();
tick();tick();
assert.equal(nodes.mask.textContent,'17 / 17');
nodes.time.oninput({target:{value:125}});
assert.equal(nodes.spill.textContent,'28 L');
nodes.case.value='stale';nodes.case.onchange();
assert.equal(nodes.alarm.textContent,'STALE');
nodes.time.oninput({target:{value:20}});
assert.equal(nodes.mode.textContent,'IDLE');
nodes.case.value='normal';nodes.case.onchange();nodes.event.onclick();
assert.equal(nodes.volume.textContent,'300 L');
console.log('Replay data, playback, scenario switch, alarm, and reset passed');
