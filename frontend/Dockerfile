FROM node:20-alpine AS build

WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm ci

COPY frontend ./
RUN npm run build

FROM nginx:1.27-alpine

COPY frontend/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist/multicloud-bill-tracker-ui/browser /usr/share/nginx/html

EXPOSE 4300

CMD ["nginx", "-g", "daemon off;"]

