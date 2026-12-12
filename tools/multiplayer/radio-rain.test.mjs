import assert from 'node:assert/strict';
import test from 'node:test';
import {RadioRain} from './web/radio-rain.mjs';

test('roster portraits distinguish login, extraction, transfer and an unknown pilot', () => {
  const draw = (mode, time) => {
    const marks = [];
    const context = {
      setTransform() {}, fillRect() {},
      fillText(text, x, y) { marks.push({text, x, y, color:this.fillStyle}); }
    };
    RadioRain.prototype.draw.call({mode, context, canvas:{clientWidth:44, clientHeight:44}, motion:{matches:false}}, time);
    return marks;
  };
  const login = draw('logging-in', 500);
  assert.deepEqual(new Set(login.map(mark => mark.text)), new Set(['.', ':']));
  const headY = (mode, time) => draw(mode, time).find(mark => mark.x === 0 && mark.color === '#effff7').y;
  assert.ok(headY('hacking', 500) < headY('hacking', 1000));
  assert.ok(headY('synchronizing', 500) > headY('synchronizing', 1000));
  assert.ok(new Set(draw('synchronizing', 500).map(mark => mark.color)).size >= 4);
  assert.deepEqual(draw('ready', 500).map(({text, x, y}) => ({text, x, y})), [{text:'?', x:22, y:22}]);
});
