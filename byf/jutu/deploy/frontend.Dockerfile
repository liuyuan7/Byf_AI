# BYF·聚途平台 前端镜像：Node 构建 Vite 产物 → Nginx 托管 + 反向代理
# ---------- 阶段 1：构建前端 ----------
FROM node:20-alpine AS build

WORKDIR /app
# 国内镜像加速（海外服务器可去掉 --registry）
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --registry=https://registry.npmmirror.com

COPY frontend/ ./
RUN npm run build

# ---------- 阶段 2：Nginx 运行 ----------
FROM nginx:alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80
