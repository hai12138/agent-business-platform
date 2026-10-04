import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({envDir:false,plugins:[react(),{
  name:'s6-isolated-navigation',configureServer(server){server.middlewares.use((request,_response,next)=>{
    const [path,query]=(request.url??'').split('?');
    if(path.startsWith('/settings/')||path.startsWith('/agents/'))request.url='/tests/s6-model-metadata-fixture.html'+(query?'?'+query:'');
    next();
  });},
}],server:{host:'127.0.0.1',strictPort:true}});
