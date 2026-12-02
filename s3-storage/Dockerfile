FROM node:18.5.0-alpine
WORKDIR /usr/src/app
COPY package*.json ./
RUN npm ci
COPY tsconfig.json ./
COPY ./src ./src
RUN npm run build
RUN npm prune --omit=dev
CMD npm start
