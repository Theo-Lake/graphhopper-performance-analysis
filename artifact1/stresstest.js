import workload from './workload.js'


// vus = virtual user amount
// duration = how long it waits for before another req
// Stages can be added to ramp up, stable and ramp down user amounts.
// in stages, target = vus

const stages = [];
for (let rate = 2; rate <= 100; rate += 2) {
  stages.push({ duration: '5s',  target: rate });   // ramp to the new level
  stages.push({ duration: '20s', target: rate });   // hold it
}

export const options = {
    scenarios: {
        stress: {
            executor: 'ramping-arrival-rate',
            preAllocatedVUs: 50,
            maxVUs: 200,
            stages: stages,
        }
    },
            thresholds: {
                http_req_duration: ['p(95)<500'],
                http_req_failed: ['rate<0.01'],
                dropped_iterations: ['count==0'],
    }
}

export default workload;

// Stress tests should slowly ramp up request until it breaks.