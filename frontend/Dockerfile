FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

RUN npx vite build

ENV PORT=5179
EXPOSE 5179

CMD ["npm", "run", "preview"]
