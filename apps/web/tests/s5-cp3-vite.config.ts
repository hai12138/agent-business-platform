import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
// Browser-only transport double. No personal env, shared proxy or normal delivery entry.
export default defineConfig({envDir:false,plugins:[react(),{
 name:'cp3-isolated-navigation',configureServer(server){
  server.middlewares.use((request,_response,next)=>{
   const [path,query]=(request.url??'').split('?');
   if(path==='/portal'||path==='/my-work'||path==='/h5'||path.startsWith('/agents/')||path.startsWith('/h5/instances/')||path.startsWith('/my-work/instances/'))request.url='/tests/s5-cp3-fixture.html'+(query?'?'+query:'');
   next();
  });
 },
}],server:{host:'127.0.0.1',strictPort:true}});
