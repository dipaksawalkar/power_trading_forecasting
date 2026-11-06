# Frontend image: builds the React site, then serves the finished files with nginx.
# Build context = the frontend folder.

# ---- stage 1: build ----
FROM node:20-alpine AS build
WORKDIR /web
COPY package.json ./
# package-lock.json is copied too if you have one (the * makes it optional)
COPY package-lock.json* ./
RUN npm install
COPY . .
# The browser (not the container) calls the API, so this is the address as seen from your browser
ARG VITE_API_URL=http://localhost:8000
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# ---- stage 2: serve ----
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
EXPOSE 80
