import { useId } from "react";
import { motion } from "framer-motion";

/**
 * 3D sculpted SVG Brand Logo built from the uploaded mark.
 * Uses CSS variables (--logo-c1 .. --logo-c5, --logo-depth, --logo-star-1/2)
 * by default so colors stay original right now and can be recolored anytime,
 * or overridden via optional `colors` prop.
 */
function BrandLogo3D({ size = 44, colors }) {
  const uid = useId().replace(/:/g, "");

  const styleVars = colors
    ? {
        "--logo-c1": colors.c1,
        "--logo-c2": colors.c2,
        "--logo-c3": colors.c3,
        "--logo-c4": colors.c4,
        "--logo-c5": colors.c5,
        "--logo-depth": colors.depth,
        "--logo-star-1": colors.star1,
        "--logo-star-2": colors.star2,
      }
    : undefined;

  return (
    <motion.div
      className="brand-logo-3d-badge"
      style={{ width: size, height: size, ...styleVars }}
      whileHover={{ scale: 1.08, rotateY: 14, rotateX: -8 }}
      whileTap={{ scale: 0.94 }}
      transition={{ type: "spring", stiffness: 320, damping: 20 }}
    >
      <motion.svg
        className="brand-logo-3d-svg"
        viewBox="0 0 120 120"
        role="img"
        aria-label="Website 3D Logo"
        animate={{ y: [0, -1.8, 0] }}
        transition={{ duration: 3.8, repeat: Infinity, ease: "easeInOut" }}
      >
        <defs>
          <linearGradient
            id={`main-${uid}`}
            x1="26"
            y1="26"
            x2="94"
            y2="92"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="var(--logo-c1, #4b043b)" />
            <stop offset="32%" stopColor="var(--logo-c2, #9b0752)" />
            <stop offset="65%" stopColor="var(--logo-c3, #df1b4b)" />
            <stop offset="86%" stopColor="var(--logo-c4, #f65b35)" />
            <stop offset="100%" stopColor="var(--logo-c5, #ff982e)" />
          </linearGradient>

          <linearGradient
            id={`bowl-${uid}`}
            x1="40"
            y1="26"
            x2="80"
            y2="66"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="var(--logo-c1, #4b043b)" />
            <stop offset="52%" stopColor="var(--logo-c2, #9b0752)" />
            <stop offset="100%" stopColor="var(--logo-c4, #f65b35)" />
          </linearGradient>

          <linearGradient
            id={`leg-${uid}`}
            x1="54"
            y1="62"
            x2="95"
            y2="90"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="var(--logo-c2, #9b0752)" />
            <stop offset="48%" stopColor="var(--logo-c3, #df1b4b)" />
            <stop offset="82%" stopColor="var(--logo-c4, #f65b35)" />
            <stop offset="100%" stopColor="var(--logo-c5, #ff982e)" />
          </linearGradient>

          <linearGradient
            id={`star-${uid}`}
            x1="75"
            y1="24"
            x2="92"
            y2="42"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="var(--logo-star-1, #ff703d)" />
            <stop offset="100%" stopColor="var(--logo-star-2, #d8184b)" />
          </linearGradient>

          <linearGradient
            id={`rim-${uid}`}
            x1="28"
            y1="24"
            x2="86"
            y2="86"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="#ffffff" stopOpacity="0.52" />
            <stop offset="50%" stopColor="#ffffff" stopOpacity="0.14" />
            <stop offset="100%" stopColor="#ffffff" stopOpacity="0.34" />
          </linearGradient>
        </defs>

        {/* 3D Extruded Back Depth Layer */}
        <g
          transform="translate(2.4, 3.2)"
          fill="var(--logo-depth, #2a0221)"
          opacity="0.88"
        >
          <path d="M 38 28 C 44 37, 36 52, 28 67 C 22 79, 28 92, 41 92 C 49 92, 54 80, 56 64 C 50 74, 43 79, 38 77 C 33 75, 34 65, 38 54 C 42 44, 45 36, 38 28 Z" />
          <path d="M 38 28 C 51 25, 68 27, 76 37 C 83 46, 80 59, 66 64 L 55 64 C 58 52, 55 39, 43 32 Z" />
          <path d="M 55 64 L 66 64 C 73 73, 81 82, 93 87 C 81 92, 68 89, 59 77 C 56 72, 55 68, 55 64 Z" />
        </g>

        {/* Lower-right flowing leg */}
        <path
          d="M 55 64 L 66 64 C 73 73, 81 82, 93 87 C 81 92, 68 89, 59 77 C 56 72, 55 68, 55 64 Z"
          fill={`url(#leg-${uid})`}
        />
        <path
          d="M 55 64 L 66 64 L 68 68 C 61 68, 57 67, 55 64 Z"
          fill="var(--logo-depth, #2a0221)"
          opacity="0.34"
        />

        {/* Upper-right sculpted bowl */}
        <path
          d="M 38 28 C 51 25, 68 27, 76 37 C 83 46, 80 59, 66 64 L 55 64 C 58 52, 55 39, 43 32 Z"
          fill={`url(#bowl-${uid})`}
        />

        {/* Sweeping left stem & teardrop curve */}
        <path
          d="M 38 28 C 44 37, 36 52, 28 67 C 22 79, 28 92, 41 92 C 49 92, 54 80, 56 64 C 50 74, 43 79, 38 77 C 33 75, 34 65, 38 54 C 42 44, 45 36, 38 28 Z"
          fill={`url(#main-${uid})`}
        />

        {/* 3D Specular Rim Highlights */}
        <path
          d="M 40 29.5 C 52 27, 67 28.8, 74.5 38 C 79.5 44.5, 79 54, 70.5 60.5"
          fill="none"
          stroke={`url(#rim-${uid})`}
          strokeWidth="1.5"
          strokeLinecap="round"
        />
        <path
          d="M 39 30.5 C 43 39, 35 53, 28 67 C 24 75.5, 26.5 85.5, 35 89.5"
          fill="none"
          stroke={`url(#rim-${uid})`}
          strokeWidth="1.3"
          strokeLinecap="round"
        />

        {/* Twinkling 3D 4-Point Sparkle Star */}
        <motion.g
          style={{ transformOrigin: "83px 32px" }}
          animate={{ scale: [1, 1.15, 1], rotate: [0, 8, 0] }}
          transition={{ duration: 3.2, repeat: Infinity, ease: "easeInOut" }}
        >
          <path
            transform="translate(1.4, 2)"
            d="M 83 22 C 84.4 28.6, 86.4 30.6, 93 32 C 86.4 33.4, 84.4 35.4, 83 42 C 81.6 35.4, 79.6 33.4, 73 32 C 79.6 30.6, 81.6 28.6, 83 22 Z"
            fill="var(--logo-depth, #2a0221)"
            opacity="0.65"
          />
          <path
            d="M 83 22 C 84.4 28.6, 86.4 30.6, 93 32 C 86.4 33.4, 84.4 35.4, 83 42 C 81.6 35.4, 79.6 33.4, 73 32 C 79.6 30.6, 81.6 28.6, 83 22 Z"
            fill={`url(#star-${uid})`}
          />
        </motion.g>
      </motion.svg>
    </motion.div>
  );
}

export default BrandLogo3D;
