import http from 'k6/http';
import { sleep } from 'k6';
import { Counter } from 'k6/metrics';
const failed = new Counter('checkout_failed');
export const options = { scenarios: { shop: { executor: 'constant-vus', vus: 4, duration: '24h', gracefulStop: '5s' } } };
export default function () {
  const incident = __ENV.MODE === 'incident';
  const code = incident && (__ITER + __VU * 13) % 100 === 0 ? 'EXPIRED' : (__ITER % 2 === 0 ? 'WELCOME10' : '');
  const r = http.post('http://app:8080/api/checkout', JSON.stringify({productId: 1 + (__ITER % 3), code}), {headers:{'Content-Type':'application/json'}, timeout:'8s'});
  if (r.status !== 200) failed.add(1);
  sleep(0.15);
}
