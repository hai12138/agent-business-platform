import type { BlueprintGraph } from './business-workspace';

/** Layout evidence transcribed from formal B03/B07/B16/B17. Synthetic procurement only. */
export const procurementGraphs:Record<'roles'|'capability'|'data',BlueprintGraph>={
  roles:{lanes:[{id:'requester',label:'申请人',top:0,height:20},{id:'department',label:'部门经理',top:20,height:18},{id:'general',label:'总经理',top:38,height:20},{id:'buyer',label:'采购专员',top:58,height:22},{id:'platform',label:'平台',top:80,height:20}],nodes:[
    {id:'start',label:'开始',kind:'terminal',tone:'green',x:17,y:5,w:10,h:8},
    {id:'request',nodeId:'request',label:'提交采购申请',kind:'task',tone:'blue',x:33,y:5,w:23,h:8},
    {id:'department',nodeId:'department',label:'部门经理审批',kind:'task',tone:'blue',x:33,y:26,w:23,h:8},
    {id:'amount',label:'金额 > 5 万？',kind:'condition',tone:'amber',x:35,y:39,w:19,h:8},
    {id:'manager',nodeId:'manager',label:'总经理审批',kind:'task',tone:'blue',x:33,y:50,w:23,h:8},
    {id:'create-order',nodeId:'create-order',label:'创建采购订单',kind:'task',tone:'blue',x:55,y:65,w:24,h:8},
    {id:'exception',nodeId:'exception',label:'异常人工处理',kind:'task',tone:'red',x:78,y:44,w:21,h:8},
    {id:'result',nodeId:'result',label:'记录 ERP 结果',kind:'task',tone:'purple',x:55,y:86,w:24,h:8},
    {id:'end',label:'完成',kind:'terminal',tone:'green',x:86,y:86,w:11,h:8}
  ],edges:[
    {id:'start-request',points:[[27,9],[33,9]]},
    {id:'request-department',points:[[44.5,13],[44.5,26]]},
    {id:'department-amount',points:[[44.5,34],[44.5,39]]},
    {id:'amount-manager',points:[[44.5,47],[44.5,50]],label:'是',labelAt:[47,47]},
    {id:'amount-create',points:[[54,43],[74,43],[74,65]],label:'否',labelAt:[64,40]},
    {id:'manager-create',points:[[44.5,58],[44.5,69],[55,69]]},
    {id:'department-exception',points:[[56,30],[90,30],[90,44]],label:'拒绝 / 异常',labelAt:[80,34],tone:'red',dashed:true},
    {id:'create-exception',points:[[79,69],[90,69],[90,52]],label:'API 失败',labelAt:[81,60],tone:'red',dashed:true},
    {id:'create-result',points:[[67,73],[67,86]]},
    {id:'result-end',points:[[79,90],[86,90]]}
  ]},
  capability:{nodes:[
    {id:'business',label:'采购业务',kind:'group',tone:'blue',x:34,y:6,w:32,h:15},
    {id:'request',nodeId:'request',label:'申请能力',kind:'group',tone:'blue',x:5,y:32,w:31,h:15},
    {id:'approval',nodeId:'department',label:'审批能力',kind:'group',tone:'purple',x:34,y:32,w:32,h:15},
    {id:'order',nodeId:'create-order',label:'创建订单能力',kind:'group',tone:'green',x:64,y:32,w:31,h:15},
    {id:'authorization',label:'全局角色与业务授权',kind:'resource',tone:'purple',x:6,y:65,w:31,h:15},
    {id:'dependencies',label:'Enterprise Capability 与 Knowledge Version',kind:'resource',tone:'green',x:62,y:65,w:32,h:15}
  ],edges:[
    {id:'business-request',points:[[50,21],[50,26],[20.5,26],[20.5,32]]},
    {id:'business-approval',points:[[50,21],[50,32]]},
    {id:'business-order',points:[[50,21],[50,26],[79.5,26],[79.5,32]]},
    {id:'request-authorization',points:[[20.5,47],[20.5,65]]},
    {id:'approval-authorization',points:[[50,47],[50,56],[21.5,56],[21.5,65]]},
    {id:'order-dependencies',points:[[79.5,47],[79.5,56],[78,56],[78,65]]}
  ]},
  data:{nodes:[
    {id:'form',nodeId:'request',label:'业务资料表单',kind:'group',tone:'blue',x:5,y:6,w:32,h:15},
    {id:'approved',nodeId:'department',label:'已审批申请快照',kind:'group',tone:'purple',x:62,y:6,w:32,h:15},
    {id:'contract',nodeId:'create-order',label:'标准请求契约',kind:'group',tone:'blue',x:5,y:37,w:32,h:15},
    {id:'mapping',nodeId:'create-order',label:'ERP API映射',kind:'group',tone:'green',x:62,y:37,w:32,h:15},
    {id:'event',nodeId:'result',label:'事件验签与去重',kind:'group',tone:'amber',x:5,y:68,w:32,h:15},
    {id:'result',nodeId:'result',label:'业务记录与结果',kind:'group',tone:'green',x:62,y:68,w:32,h:15}
  ],edges:[
    {id:'form-approved',points:[[37,13.5],[78,13.5],[78,6]]},
    {id:'form-contract',points:[[21,21],[21,37]]},
    {id:'approved-mapping',points:[[78,21],[78,37]]},
    {id:'contract-mapping',points:[[37,44.5],[62,44.5]]},
    {id:'mapping-event',points:[[78,52],[78,60],[21,60],[21,68]]},
    {id:'event-result',points:[[37,75.5],[78,75.5],[78,68]]}
  ]}
};

export function procurementWorkflowXml(){
  const graph=procurementGraphs.roles,escape=(value:string)=>value.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
  const nodeTypes:Record<string,string>={start:'startEvent',end:'endEvent',amount:'exclusiveGateway','create-order':'serviceTask',result:'serviceTask'};
  const flowNodes:Record<string,[string,string]>={'start-request':['start','request'],'request-department':['request','department'],'department-amount':['department','amount'],'amount-manager':['amount','manager'],'amount-create':['amount','create-order'],'manager-create':['manager','create-order'],'department-exception':['department','exception'],'create-exception':['create-order','exception'],'create-result':['create-order','result'],'result-end':['result','end']};
  const nodes=graph.nodes.map(node=>'<bpmn:'+(nodeTypes[node.id]??'userTask')+' id="'+node.id+'" name="'+escape(node.label)+'"/>').join('');
  const flows=graph.edges.map(edge=>'<bpmn:sequenceFlow id="'+edge.id+'" sourceRef="'+flowNodes[edge.id][0]+'" targetRef="'+flowNodes[edge.id][1]+'"'+(edge.label?' name="'+escape(edge.label)+'"':'')+'/>').join('');
  const shapes=graph.nodes.map(node=>'<bpmndi:BPMNShape id="shape-'+node.id+'" bpmnElement="'+node.id+'"><dc:Bounds x="'+node.x*10+'" y="'+node.y*6+'" width="'+node.w*10+'" height="'+node.h*6+'"/></bpmndi:BPMNShape>').join('');
  const edges=graph.edges.map(edge=>'<bpmndi:BPMNEdge id="edge-'+edge.id+'" bpmnElement="'+edge.id+'">'+edge.points.map(([x,y])=>'<di:waypoint x="'+x*10+'" y="'+y*6+'"/>').join('')+'</bpmndi:BPMNEdge>').join('');
  return '<?xml version="1.0" encoding="UTF-8"?><bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" xmlns:di="http://www.omg.org/spec/DD/20100524/DI" id="definitions" targetNamespace="https://example.test/platform"><bpmn:process id="process" isExecutable="false">'+nodes+flows+'</bpmn:process><bpmndi:BPMNDiagram id="diagram"><bpmndi:BPMNPlane id="plane" bpmnElement="process">'+shapes+edges+'</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>';
}
