import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  serverExternalPackages: ["geotiff"],
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
