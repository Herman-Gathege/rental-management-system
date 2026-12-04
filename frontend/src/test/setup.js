// frontend/src/test/setup.js
// Global test setup: jest-dom matchers + a clean localStorage between tests.
import '@testing-library/jest-dom/vitest';
import { afterEach } from 'vitest';
import { cleanup } from '@testing-library/react';

afterEach(() => {
  cleanup();
  localStorage.clear();
});