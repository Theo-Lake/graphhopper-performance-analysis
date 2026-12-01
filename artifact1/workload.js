import http, { url } from 'k6/http';
import { SharedArray } from 'k6/data';
import { check } from 'k6';

const URL = "http://172.23.9.254:8989"

const pairs = new SharedArray('pairs', function () {
  return JSON.parse(open('./pairs.json'));
});

export default () => {
    // Getting the random pair
    const n = Math.floor(Math.random() * pairs.length);
    const {from,to} = pairs[n];

    // get third point
    const c = pairs[(n + 1) % pairs.length].from;

    const car = http.get(`${URL}/route?point=${from}&point=${to}&profile=car`,
        {tags: {name: 'car'}});

    const bike = http.get(`${URL}/route?point=${from}&point=${to}&profile=bike`,
        {tags: {name: 'bike'}});
    
    const bikeVia = http.get(`${URL}/route?point=${from}&point=${c}&point=${to}&profile=bike`,
        {tags: {name: 'bike_via'}});

    check(car, {'car status is 200': (r) => r.status == 200});
    check(bike, {'bike status is 200': (r) => r.status == 200});
    check(bikeVia, {'bikeVia status is 200': (r) => r.status == 200});
}