import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: process.env.STATIC_EXPORT === "true" ? "export" : "standalone",
  cacheComponents: process.env.STATIC_EXPORT !== "true",
  partialPrefetching: process.env.STATIC_EXPORT !== "true",
  trailingSlash: process.env.STATIC_EXPORT === "true",
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
