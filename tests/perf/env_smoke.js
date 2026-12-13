// Lightweight k6 smoke script for environment verification (no production target).
import { check } from 'k6';

export const options = {
  vus: 1,
  iterations: 1,
};

export default function () {
  check(1 + 1, {
    'basic arithmetic works': (v) => v === 2,
  });
}
