import test from 'node:test';
import assert from 'node:assert/strict';
import {testRelays} from './web/relay-test.mjs';

const configuration = [{urls:[
  'stun:relay.example.test:3478',
  'turns:relay.example.test:443?transport=tcp',
  'turns:relay.example.test:8443?transport=tcp',
  'turn:relay.example.test:3478?transport=udp'
], username:'temporary test user', credential:'temporary test secret'}];

test('each TURN address is probed independently and only diagnostic fields are returned', async () => {
  const checked = [], closed = [];
  class TestConnection {
    constructor({iceServers, iceTransportPolicy}) {
      assert.equal(iceTransportPolicy, 'relay');
      assert.equal(iceServers.length, 1);
      this.url = iceServers[0].urls;
      checked.push(this.url);
    }
    createDataChannel() {}
    async createOffer() { return {}; }
    async setLocalDescription() {
      if (this.url.includes(':443?')) this.onicecandidate({candidate:{type:'relay'}});
      else if (this.url.includes(':8443?')) {
        this.onicecandidateerror({errorCode:701});
        this.onicecandidate({candidate:null});
      }
    }
    close() { closed.push(this.url); }
  }

  const results = await testRelays(configuration, {PeerConnection:TestConnection, timeoutMs:20});
  assert.equal(checked.length, 3);
  assert.deepEqual([...closed].sort(), [...checked].sort());
  assert.deepEqual(results.map(({elapsedMs, ...result}) => {
    assert.ok(elapsedMs >= 0);
    return result;
  }), [
    {port:443, transport:'TLS', state:'allocated', codes:[]},
    {port:8443, transport:'TLS', state:'no-address', codes:[701]},
    {port:3478, transport:'UDP', state:'timed-out', codes:[]}
  ]);
});
