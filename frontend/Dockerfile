FROM node:20-alpine

WORKDIR /app

COPY package.json package-lock.json* ./

RUN npm install --no-audit --no-fund --fetch-retries=10 --fetch-retry-mintimeout=30000 --fetch-retry-maxtimeout=180000

COPY . .

EXPOSE 3000

CMD ["npm", "run", "dev"]