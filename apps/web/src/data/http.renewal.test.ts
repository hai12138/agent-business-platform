import { expect,it,vi } from 'vitest';
import { MemoryAccessToken } from './access';
import { HttpRepository } from './http';

it('rejects an old HTTP 401 without clearing a verified rotation or replaying a write',async()=>{
  const token=new MemoryAccessToken();token.accept('first-synthetic',60);
  let resolve!:(value:Response)=>void;
  const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{resolve=done;}));
  const http=new HttpRepository('/api',transport,token),pending=http.request('/synthetic','POST',{value:'synthetic'});
  token.rotate('renewed-synthetic',60,token.credentialSnapshot());
  resolve(new Response(null,{status:401}));
  await expect(pending).rejects.toMatchObject({status:401,code:'permission'});expect(token.read()).toBe('renewed-synthetic');
  expect(transport).toHaveBeenCalledTimes(1);
  expect(transport.mock.calls[0][1]?.method).toBe('POST');
  expect(transport.mock.calls[0][1]?.body).toBe(JSON.stringify({value:'synthetic'}));
  transport.mockResolvedValueOnce(new Response(null,{status:401}));token.recheck();
  await expect(http.request('/synthetic')).rejects.toMatchObject({status:401,code:'permission'});expect(token.read()).toBe('');
  expect(transport).toHaveBeenCalledTimes(2);
  expect(new Headers(transport.mock.calls[1][1]?.headers).get('Authorization')).toBe('Bearer renewed-synthetic');
});
