function relayEndpoints(servers) {
  return servers.flatMap(server => {
    const urls = Array.isArray(server.urls) ? server.urls : [server.urls];
    return urls.flatMap(url => {
      const match = /^(turns?):(?:\[[^\]]+\]|[^:/?]+)(?::(\d+))?(\?|$)/i.exec(url);
      if (!match) return [];
      const tls = match[1].toLowerCase() === 'turns';
      const port = Number(match[2] ?? (tls ? 5349 : 3478));
      return [{iceServer:{...server, urls:url}, port, transport:tls ? 'TLS' :
        new URL(url).searchParams.get('transport') === 'tcp' ? 'TCP' : 'UDP'}];
    });
  });
}

function testEndpoint({iceServer, port, transport}, PeerConnection, timeoutMs) {
  return new Promise(resolve => {
    const started = performance.now();
    const codes = new Set();
    let pc, timer, finished = false;
    const complete = state => {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      pc?.close();
      resolve({port, transport, state, elapsedMs:Math.round(performance.now() - started), codes:[...codes]});
    };
    try {
      pc = new PeerConnection({iceServers:[iceServer], iceTransportPolicy:'relay'});
      pc.onicecandidate = ({candidate}) => {
        if (candidate && (candidate.type === 'relay' || /\btyp relay\b/.test(candidate.candidate))) complete('allocated');
        else if (!candidate) complete('no-address');
      };
      pc.onicecandidateerror = ({errorCode}) => {
        if (Number.isInteger(errorCode) && errorCode >= 300 && errorCode <= 799) codes.add(errorCode);
      };
      timer = setTimeout(() => complete('timed-out'), timeoutMs);
      pc.createDataChannel('relay-test');
      pc.createOffer().then(offer => pc.setLocalDescription(offer)).catch(() => complete('browser-error'));
    } catch {
      complete('browser-error');
    }
  });
}

export async function testRelays(servers, {PeerConnection = globalThis.RTCPeerConnection, timeoutMs = 12000} = {}) {
  return Promise.all(relayEndpoints(servers).map(endpoint => testEndpoint(endpoint, PeerConnection, timeoutMs)));
}
