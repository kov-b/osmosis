import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Osmosis — Knowledge-to-Lifestyle Compiler",
    short_name: "Osmosis",
    description:
      "Compile saved Reels, X threads, and excerpts into circadian routines governed by cognitive load budgets.",
    start_url: "/",
    display: "standalone",
    background_color: "#090d16",
    theme_color: "#047857",
    categories: ["productivity", "health", "education"],
  };
}
