const labels:Record<string,string>={starting:'启动中',running:'运行中',completed:'已完成',cancelled:'已取消',intervention_required:'需要介入',pending:'等待处理',dispatching:'正在核实',succeeded:'已确认',failed:'失败',outcome_unknown:'结果待核实',unclaimed:'待认领',assigned:'已分配',in_progress:'处理中'};
export const runtimeLabel=(value:string)=>labels[value]??value;
