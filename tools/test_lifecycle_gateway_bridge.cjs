/* Test infrastructure only: relay unchanged bytes between an isolated Linux Gateway and
 * its native-host TEST API. The pinned Gateway still owns all protocol checks/execution.
 * Never route to an arbitrary address, mutate a request, or read host credentials. */
const net = require('node:net');
const { spawn } = require('node:child_process');
const apiPort = Number(process.argv[2]);
if (!Number.isInteger(apiPort) || apiPort < 1024 || apiPort > 65535) throw Error('invalid_fixture_port');
function relay(port, host, target, bind) {
  return net.createServer(client => {
    const peer = net.connect(target, host);
    client.pipe(peer).pipe(client);
    client.on('error', () => peer.destroy());
    peer.on('error', () => client.destroy());
    client.on('close', () => peer.destroy());
  }).listen(port, bind);
}
relay(18103, 'host.docker.internal', apiPort, '127.0.0.1');
relay(18101, '127.0.0.1', 18102, '0.0.0.0');
const child = spawn(process.execPath, ['/gateway/gateway.mjs', '18102', '/fixture/gateway.json', '/state'], { stdio: 'inherit' });
for (const signal of ['SIGTERM', 'SIGINT']) process.on(signal, () => child.kill(signal));
child.on('exit', code => process.exit(code ?? 1));
