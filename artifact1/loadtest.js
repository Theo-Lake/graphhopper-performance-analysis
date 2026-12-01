import workload from './workload.js'

// shared array can be used to change data per request so its realistic.


// vus = virtual user amount
// duration = how long it waits for before another req
// Stages can be added to ramp up, stable and ramp down user amounts.
// in stages, target = vus
export const options = {
    vus: 1,
    duration: '5m'
}

export default workload;

// Test if system handles expected and peak target within performance limits.
