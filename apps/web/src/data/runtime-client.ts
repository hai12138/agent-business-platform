import {platform} from './service';
import {RuntimeRepository,RuntimeService} from './workflow-runtime';

/** Explicit real modules only. Mock/Hybrid preview remains the existing complete experience. */
export const realRuntimeEnabled=()=>platform.modeFor('work')==='api'||platform.modeFor('instances')==='api';
export const runtimeClient=new RuntimeService(new RuntimeRepository(platform.http));
