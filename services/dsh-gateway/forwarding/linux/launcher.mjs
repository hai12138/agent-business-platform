// A separately identified Linux target; it never impersonates the Windows payload pin.
if (process.platform !== 'linux' || process.arch !== 'x64' || process.version !== 'v24.13.0')
  throw Error('linux_target_runtime_mismatch');
await import('./gateway-runtime.mjs');
