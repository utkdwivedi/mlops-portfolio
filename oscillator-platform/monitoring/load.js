import http from 'k6/http';
import exec from 'k6/execution';
import { check } from 'k6';
const seconds=Number(__ENV.SECONDS_TEST), rate=Number(__ENV.RPS);
export const options={
  scenarios:{fixed:{executor:'constant-arrival-rate',rate:rate,timeUnit:'1s',
    duration:seconds+'s',preAllocatedVUs:48,maxVUs:96,gracefulStop:'6s'}},
  thresholds:{http_req_failed:['rate<0.001'],checks:['rate>0.999'],
              http_req_duration:['p(95)<120'],dropped_iterations:['count==0']},
  summaryTrendStats:['avg','min','med','p(95)','p(99)','max'],
};
export default function(){
  const i=exec.scenario.iterationInTest;
  const body=JSON.stringify({time_s:(i%241)/40,damping_ratio:.05+((i*97)%400+.5)/1000,omega_rad_s:.8+((i*29)%100)/100});
  const r=http.post('http://k3d-osc-lab-server-0:31814/predict',body,{headers:{'Content-Type':'application/json'},timeout:'3s'});
  const good=check(r,{'valid oscillator response':res=>{
    try {const b=res.json();return res.status===200 && b.model_version==='spring-1.0.0' && b.predictions.length===1 &&
      Number.isFinite(b.predictions[0].displacement_m) && Number.isFinite(b.predictions[0].velocity_m_s);}
    catch(e){return false;}
  }});
  console.log([Date.now(),i,r.status,r.timings.duration,good?1:0].join(','));
}
export function handleSummary(data){return {'/results/summary.json':JSON.stringify({rate,seconds,metrics:data.metrics},null,2)};}
