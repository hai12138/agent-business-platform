import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({envDir:false,plugins:[react(),{name:'model-selection-fixture',configureServer(server){server.middlewares.use((request,_response,next)=>{if(request.url?.startsWith('/settings/models'))request.url='/tests/model-selection-fixture.html'+(request.url.includes('?')?'?'+request.url.split('?')[1]:'');next();});}}],server:{host:'127.0.0.1',strictPort:true}});
