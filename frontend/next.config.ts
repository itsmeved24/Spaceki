import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",      // Required for Docker multi-stage build
  poweredByHeader: false,
  experimental: {
    optimizePackageImports: ["lucide-react"],
  },
};

export default nextConfig;
