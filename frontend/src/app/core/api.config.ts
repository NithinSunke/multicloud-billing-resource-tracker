const protocol = window.location.protocol;
const hostname = window.location.hostname;

export const apiConfig = {
  baseUrl: '/api/v1',
  directBaseUrl: `${protocol}//${hostname}:8001/api/v1`
};
