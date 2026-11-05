import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {CalendarConfiguration,CalendarEditor} from './CalendarWorkspace';
import type {CalendarDefinition} from '../data/calendar-domain';
it('shows actual weekday, overnight and date exceptions without claiming an activated SLA',()=>{
 const value:CalendarDefinition={profile:'opening-hours-working-time.v1',timezone:'Asia/Shanghai',weekly:[{weekday:1,start_minute:1320,end_minute:120}],exceptions:[{date:'2026-11-05',intervals:[]}]};
 const html=renderToStaticMarkup(<CalendarConfiguration value={value}/>);
 for(const text of ['Asia/Shanghai','星期一','22:00','02:00','次日','2026-11-05','休息'])expect(html).toContain(text);
 expect(html).not.toContain('SLA 已启用');
});
it('uses the existing scrolling modal and explicit save footer',()=>{
 const html=renderToStaticMarkup(<CalendarEditor current={null} timezones={['Asia/Shanghai','UTC']} busy={false} onSave={()=>{}} onClose={()=>{}}/>);
 for(const text of ['新增工作日历','日历名称','日历时区','每周工作时段','特殊日期','保存日历'])expect(html).toContain(text);
 expect(html).toContain('modal-scroll-body');expect(html).not.toContain('自动发布');
});

it('exposes original-request recovery inside a pending modal and leaves the save locked',()=>{
 const html=renderToStaticMarkup(<CalendarEditor current={null} timezones={['UTC']} busy={false} pending error="修改结果未知" onRecover={()=>{}} onSave={()=>{}} onClose={()=>{}}/>);
 expect(html).toContain('读取原日历操作');expect(html).toContain('日历操作结果待核实');expect(html).toContain('修改结果未知');expect(html).toMatch(/disabled=""[^>]*>保存日历/);expect(html).toContain('<fieldset');
});
