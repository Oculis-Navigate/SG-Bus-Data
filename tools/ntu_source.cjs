// Run with Playwright Chromium. Only project public stop/line and timetable fields.
// Never persist browser state, HTTP envelopes, map credentials or vehicle observations.
const { chromium } = require('playwright');
const fs = require('node:fs');
const origin = 'https://apps.ntu.edu.sg';
const schedule = 'https://www.ntu.edu.sg/about-us/visiting-ntu/internal-campus-shuttle';
async function collect(browser) {
  const page = await browser.newPage({viewport:{width:430,height:900}, timezoneId:'Asia/Singapore',locale:'en-SG'});
  page.setDefaultTimeout(45000);
  page.on('response',r=>{
    const url=new URL(r.url());
    if(url.origin===origin && (r.status()>=400 || url.pathname.endsWith('/DataActionGetPickupCheckPoints'))) {
      console.log('Omnibus',r.request().resourceType(),r.status());
    }
  });
  const capture = () => page.waitForResponse(async r=>{
    const url=new URL(r.url());
    if(url.origin!==origin || !url.pathname.endsWith('/DataActionGetPickupCheckPoints') || r.status()!==200) return false;
    const count=(await r.json()).data?.PickupPoints?.PickupPointResult?.Pickuppoint?.List?.length;
    console.log('Pickup count',count);
    return count>0;
  });
  // Reuse the public Blue screen action in this ephemeral anonymous context.
  // It does not depend on third-party map rendering or optional notice overlays.
  const screen = name => page.waitForResponse(r=>new URL(r.url()).origin===origin &&
    new URL(r.url()).pathname.endsWith('/'+name) && r.status()===200);
  const [initial,inventory,notices,times,days]=await Promise.all([
    capture(),screen('DataActionGetRoutesList'),screen('DataActionGetAnnoucement'),
    screen('ActionSyncFMS_RouteMinMaxTimes'),screen('ActionSyncSg_SpecialDay_ss'),
    page.goto(origin+'/NTUOmnibus/',{waitUntil:'domcontentloaded'})
  ]);
  const colours=(await inventory.json()).data.RouteList.List.map(item=>item.Route).sort();
  if(colours.join('|')!=='Blue|Brown|Green|Grey|Red') throw Error('review route inventory');
  const announcements=(await notices.json()).data.AnnoucementList.Announcement.List;
  if(!Array.isArray(announcements) || announcements.length) {
    console.error('Review NTU Omnibus announcements before refreshing');
    throw Error('unreviewed announcement');
  }
  const records=(await times.json()).data.LocalFMS_RouteMinMaxTimes.List
    .filter(r=>r.ServiceId==='NTU' && r.RouteId==='Grey');
  if(records.length!==1) throw Error('Grey timetable missing or ambiguous');
  const windows=JSON.parse(records[0].Json).RouteMinMaxTimeResult.RouteMinMaxTime.map(r=>{
    if(r.Route!=='Grey' || r.DayType!=='Special Day') throw Error('new Grey service type');
    return [r.Dates,r.FirstTime,r.LastTime];
  });
  const dates=(await days.json()).data.LocalSg_SpecialDay_ss.List
    .filter(r=>r.RouteId==='Grey').map(r=>r.SpecialDayDate);
  const grey={windows,dates};
  if(process.argv[3]==='--calendar') return {grey};
  const action=initial.request();
  const body=action.postDataJSON();
  if(body.screenData.variables.RouteId!=='Blue' || new URL(action.url()).origin!==origin) throw Error('default route changed');
  const headers={'content-type':'application/json; charset=UTF-8','x-csrftoken':await action.headerValue('x-csrftoken') || ''};
  const routes={};
  for(const colour of colours) {
    console.log('Reading',colour);
    body.screenData.variables.RouteId=colour;
    const response=colour==='Blue' ? initial : await page.request.post(action.url(),{
      headers,data:body,maxRedirects:0,timeout:20000,failOnStatusCode:true
    });
    const {CheckPoint,PickupPoints}=(await response.json()).data;
    const stops=PickupPoints.PickupPointResult.Pickuppoint.List.map(p=>[p.Busstopcode,p.Pickupname,+p.Lat,+p.Lng]);
    const points=CheckPoint.CheckPointResult.CheckPoint.List.map(p=>[Math.round(+p.Latitude*1e6),Math.round(+p.Longitude*1e6)]);
    // Pickup row Routeid is a placeholder (0); compare the entire ordered
    // pattern, coordinates and road vertices downstream instead.
    if (!points.length || !stops.length) throw Error('incomplete '+colour);
    routes[colour]={stops,points};
    await page.waitForTimeout(1800);
  }
  console.log('Reading published timetable');
  const res=await page.goto(schedule,{waitUntil:'domcontentloaded'});
  if(!res.ok()) throw Error('schedule unavailable');
  const tables=await page.evaluate(()=>{
    const output={};
    for(const img of document.images){
      const colour=img.src.match(/campus-shuttle_(blue|red|green|brown)_/i)?.[1].toLowerCase();
      if(!colour)continue;
      const tables=Array.from(document.querySelectorAll('table')).filter(t=>img.compareDocumentPosition(t)&Node.DOCUMENT_POSITION_FOLLOWING).slice(0,2);
      if(tables.length!==2 || !tables[0].textContent.includes('First Bus Arrival Time') || output[colour])throw Error('review table layout: '+colour+' '+tables.length);
      output[colour]=tables.map(t=>Array.from(t.rows,r=>Array.from(r.cells,c=>{
        const copy=c.cloneNode(true);
        for (const br of copy.querySelectorAll('br')) br.replaceWith('\n');
        return copy.textContent.replace(/\u00a0/g,' ').trim();
      })));
    }
    return output;
  });
  return {routes,tables,grey};
}
(async()=>{
  const browser=await chromium.launch();
  try {fs.writeFileSync(process.argv[2],JSON.stringify(await collect(browser)),{flag:'wx'});}
  finally {await browser.close();}
})().catch(()=>{console.error('NTU public source not recognised or unavailable. Review manually.');process.exitCode=1;});
