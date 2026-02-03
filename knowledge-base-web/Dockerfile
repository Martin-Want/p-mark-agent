FROM node:18-alpine

WORKDIR /app

COPY knowledge-base-web/package.json /app/package.json
COPY knowledge-base-web/tsconfig.json /app/tsconfig.json
COPY knowledge-base-web/next-env.d.ts /app/next-env.d.ts
COPY knowledge-base-web/next.config.js /app/next.config.js
COPY knowledge-base-web/app /app/app

RUN npm install

EXPOSE 3000

CMD ["npm", "run", "dev"]
