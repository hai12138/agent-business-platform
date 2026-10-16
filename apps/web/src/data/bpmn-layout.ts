const NODE_TYPES=['startEvent','endEvent','intermediateCatchEvent','intermediateThrowEvent','boundaryEvent','exclusiveGateway','parallelGateway','inclusiveGateway','eventBasedGateway','complexGateway','task','userTask','serviceTask','sendTask','receiveTask','manualTask','businessRuleTask','scriptTask','callActivity','subProcess'];
const NS={bpmndi:'http://www.omg.org/spec/BPMN/20100524/DI',dc:'http://www.omg.org/spec/DD/20100524/DC',di:'http://www.omg.org/spec/DD/20100524/DI'};
const COLUMN=200,ROW=140,ORIGIN_X=100,ORIGIN_Y=100;
type Node={id:string,type:string,attachedTo?:string};
type Flow={id:string,source:string,target:string};
type Box={x:number,y:number,w:number,h:number};

const escapeXml=(value:string)=>value.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const decode=(value:string)=>value.replaceAll('&quot;','"').replaceAll('&lt;','<').replaceAll('&gt;','>').replaceAll('&amp;','&');
const attributes=(value:string)=>Object.fromEntries([...value.matchAll(/([\w:.-]+)\s*=\s*(["'])(.*?)\2/g)].map(match=>[match[1],decode(match[3])]));
const size=(type:string)=>type.endsWith('Event')?{w:36,h:36}:type.endsWith('Gateway')?{w:50,h:50}:{w:120,h:80};

/**
 * Presentation-only geometry for BPMN that carries no diagram interchange. Process semantics are
 * kept byte-for-byte; complete diagrams, collaborations and multi-process files are returned as is.
 */
export function withBpmnDiagram(xml:string):string{
  if(/<(?:[\w.-]+:)?collaboration\b/.test(xml))return xml;
  const processes=[...xml.matchAll(/<((?:[\w.-]+:)?)process\b([^>]*)>([\s\S]*?)<\/\1process>/g)];
  if(processes.length!==1)return xml;
  const processId=attributes(processes[0][2]).id;
  if(!processId)return xml;
  // Nested sub-process content lives on its own drill-down plane and is not laid out here.
  const body=processes[0][3].replace(/(<(?:[\w.-]+:)?subProcess\b[^>]*[^/]>)[\s\S]*?(<\/(?:[\w.-]+:)?subProcess>)/g,'$1$2');
  const nodes:Node[]=[...body.matchAll(new RegExp('<(?:[\\w.-]+:)?('+NODE_TYPES.join('|')+')\\b([^>]*)>','g'))].map(match=>{const attrs=attributes(match[2]);return {id:attrs.id,type:match[1],attachedTo:attrs.attachedToRef};}).filter(node=>node.id);
  const flows:Flow[]=[...body.matchAll(/<(?:[\w.-]+:)?sequenceFlow\b([^>]*)>/g)].map(match=>{const attrs=attributes(match[1]);return {id:attrs.id,source:attrs.sourceRef,target:attrs.targetRef};}).filter(flow=>flow.id&&flow.source&&flow.target);
  if(!nodes.length)return xml;
  const drawn=new Set([...xml.matchAll(/<(?:[\w.-]+:)?BPMN(?:Shape|Edge)\b([^>]*)>/g)].map(match=>attributes(match[1]).bpmnElement));
  if([...nodes,...flows].every(item=>drawn.has(item.id)))return xml;
  const stripped=xml.replace(/<((?:[\w.-]+:)?)BPMNDiagram\b[\s\S]*?<\/\1BPMNDiagram>/g,'');
  const closing=stripped.match(/<\/(?:[\w.-]+:)?definitions>\s*$/);
  if(!closing||closing.index===undefined)return xml;
  const taken=new Set([...xml.matchAll(/\bid\s*=\s*(["'])(.*?)\1/g)].map(match=>decode(match[2])));
  const uniqueId=(base:string)=>{let id=base,n=1;while(taken.has(id))id=base+'_'+n++;taken.add(id);return id;};
  const boxes=layout(nodes,flows);
  const shapes=nodes.filter(node=>boxes.has(node.id)).map(node=>{const box=boxes.get(node.id) as Box;return '<bpmndi:BPMNShape id="'+escapeXml(uniqueId(node.id+'_di'))+'" bpmnElement="'+escapeXml(node.id)+'"'+(node.type==='exclusiveGateway'?' isMarkerVisible="true"':'')+'><dc:Bounds x="'+box.x+'" y="'+box.y+'" width="'+box.w+'" height="'+box.h+'"/></bpmndi:BPMNShape>';}).join('');
  const floor=Math.max(...[...boxes.values()].map(box=>box.y+box.h))+40;
  const edges=flows.filter(flow=>boxes.has(flow.source)&&boxes.has(flow.target)).map(flow=>'<bpmndi:BPMNEdge id="'+escapeXml(uniqueId(flow.id+'_di'))+'" bpmnElement="'+escapeXml(flow.id)+'">'+route(boxes.get(flow.source) as Box,boxes.get(flow.target) as Box,nodes.some(node=>node.id===flow.source&&node.attachedTo),floor).map(([x,y])=>'<di:waypoint x="'+x+'" y="'+y+'"/>').join('')+'</bpmndi:BPMNEdge>').join('');
  const diagram='<bpmndi:BPMNDiagram id="'+escapeXml(uniqueId(processId+'_diagram'))+'"><bpmndi:BPMNPlane id="'+escapeXml(uniqueId(processId+'_plane'))+'" bpmnElement="'+escapeXml(processId)+'">'+shapes+edges+'</bpmndi:BPMNPlane></bpmndi:BPMNDiagram>';
  return declareNamespaces(stripped.slice(0,closing.index)+diagram+stripped.slice(closing.index));
}

function declareNamespaces(xml:string){
  return xml.replace(/<((?:[\w.-]+:)?definitions)\b([^>]*)>/,(tag,name:string,attrs:string)=>{
    const missing=Object.entries(NS).filter(([prefix])=>!new RegExp('\\sxmlns:'+prefix+'\\s*=').test(attrs));
    return missing.length?'<'+name+attrs+missing.map(([prefix,uri])=>' xmlns:'+prefix+'="'+uri+'"').join('')+'>':tag;
  });
}

/** Layered left-to-right placement: longest forward path decides the column, branches take new rows. */
function layout(nodes:Node[],flows:Flow[]){
  const ids=new Set(nodes.map(node=>node.id));
  const hostOf=new Map(nodes.filter(node=>node.attachedTo&&ids.has(node.attachedTo)).map(node=>[node.id,node.attachedTo as string]));
  const anchor=(id:string)=>hostOf.get(id)??id;
  const placed=nodes.filter(node=>!hostOf.has(node.id));
  const outgoing=new Map(placed.map(node=>[node.id,[] as string[]]));
  for(const flow of flows){const source=anchor(flow.source),target=anchor(flow.target);if(outgoing.has(source)&&outgoing.has(target)&&source!==target)outgoing.get(source)?.push(target);}
  const incoming=new Set([...outgoing.values()].flat());
  const roots=[...placed.filter(node=>node.type==='startEvent'),...placed.filter(node=>node.type!=='startEvent'&&!incoming.has(node.id))].map(node=>node.id);
  // Depth-first order marks back edges so loops never push their own entry further right.
  const state=new Map<string,'open'|'done'>(),order:string[]=[],discovered:string[]=[],forward=new Map<string,string[]>();
  const visit=(id:string)=>{
    state.set(id,'open');forward.set(id,[]);discovered.push(id);
    for(const next of outgoing.get(id)??[]){if(state.get(next)==='open')continue;forward.get(id)?.push(next);if(!state.has(next))visit(next);}
    state.set(id,'done');order.unshift(id);
  };
  for(const id of [...roots,...placed.map(node=>node.id)])if(!state.has(id))visit(id);
  const rank=new Map(order.map(id=>[id,0]));
  for(const id of order)for(const next of forward.get(id)??[])rank.set(next,Math.max(rank.get(next)??0,(rank.get(id)??0)+1));
  // Rows follow discovery order, so the first outgoing flow in the document stays on the main line.
  const byColumn=[...discovered].sort((a,b)=>(rank.get(a) as number)-(rank.get(b) as number));
  const row=new Map<string,number>(),used=new Map<number,Set<number>>();
  for(const id of byColumn){
    const parents=byColumn.filter(parent=>forward.get(parent)?.includes(id)&&row.has(parent));
    let wanted=parents.length?Math.min(...parents.map(parent=>row.get(parent) as number)):0;
    const column=rank.get(id) as number,taken=used.get(column)??new Set<number>();
    while(taken.has(wanted))wanted++;
    taken.add(wanted);used.set(column,taken);row.set(id,wanted);
  }
  const type=new Map(nodes.map(node=>[node.id,node.type]));
  const boxes=new Map<string,Box>(placed.map(node=>{const {w,h}=size(node.type),cx=ORIGIN_X+(rank.get(node.id) as number)*COLUMN,cy=ORIGIN_Y+(row.get(node.id) as number)*ROW;return [node.id,{x:cx-w/2,y:cy-h/2,w,h}];}));
  const perHost=new Map<string,number>();
  for(const [id,host] of hostOf){
    const box=boxes.get(host);if(!box)continue;
    const index=perHost.get(host)??0,{w,h}=size(type.get(id) as string);perHost.set(host,index+1);
    boxes.set(id,{x:box.x+box.w-w-8-index*(w+8),y:box.y+box.h-h/2,w,h});
  }
  return boxes;
}

function route(source:Box,target:Box,fromBoundary:boolean,floor:number):Array<[number,number]>{
  const sy=source.y+source.h/2,ty=target.y+target.h/2,sx=source.x+source.w,tx=target.x;
  if(fromBoundary){const bx=source.x+source.w/2,by=source.y+source.h;return ty>by&&tx>bx?[[bx,by],[bx,ty],[tx,ty]]:[[bx,by],[bx,floor],[target.x+target.w/2,floor],[target.x+target.w/2,target.y+target.h]];}
  if(tx>sx){
    if(sy===ty)return [[sx,sy],[tx,ty]];
    const mx=Math.round((sx+tx)/2);return [[sx,sy],[mx,sy],[mx,ty],[tx,ty]];
  }
  const sc=source.x+source.w/2,tc=target.x+target.w/2;
  return [[sc,source.y+source.h],[sc,floor],[tc,floor],[tc,target.y+target.h]];
}
