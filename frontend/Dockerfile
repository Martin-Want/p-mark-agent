FROM node:18-alpine

WORKDIR /app

COPY frontend/package.json /app/package.json
COPY frontend/tsconfig.json /app/tsconfig.json
COPY frontend/next-env.d.ts /app/next-env.d.ts
COPY frontend/next.config.js /app/next.config.js
COPY frontend/app /app/app

RUN npm install

EXPOSE 3000

CMD ["npm", "run", "dev"]
