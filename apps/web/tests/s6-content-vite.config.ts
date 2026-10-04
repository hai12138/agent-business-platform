import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({envDir:false,plugins:[react(),{
 name:'owned-content-browser',configureServer(server){server.middlewares.use((request,_response,next)=>{
  const [path,query]=(request.url??'').split('?');
  if(path.startsWith('/resources/'))request.url='/tests/s6-content-fixture.html'+(query?'?'+query:'');
  next();
 });},
}],server:{host:'127.0.0.1',strictPort:true,proxy:{'/api':{target:'http://127.0.0.1:18876',changeOrigin:true,rewrite:path=>path.replace(/^\/api/,'')}}}});
