import { z } from "astro/zod";

// Both Astro and the prebuild renderer must reject unusable crop rectangles.
export const socialCoverSchema = z.object({
  src: z.string().regex(/^\/(?!\/)/, "Expected a local image path starting with /"),
  crop: z.tuple([z.number().min(0), z.number().min(0), z.number().positive(), z.number().positive()])
    .refine(([left, top, width, height]) => left + width <= 1 && top + height <= 1,
      "The crop must fit inside the image")
    .optional(),
  fit: z.enum(["cover", "contain"]).optional(),
});
