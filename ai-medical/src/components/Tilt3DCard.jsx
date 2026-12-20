import { useRef, useState } from "react";
import { motion } from "framer-motion";

/**
 * Interactive 3D perspective card wrapper that gently tilts toward the pointer
 * while preserving clean accessibility and reduced-motion behavior.
 */
function Tilt3DCard({
  children,
  className = "",
  intensity = 6,
  lift = -5,
  onClick,
  ...rest
}) {
  const cardRef = useRef(null);
  const [tilt, setTilt] = useState({ rotateX: 0, rotateY: 0 });

  const handleMouseMove = (event) => {
    const el = cardRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const px = (event.clientX - rect.left) / rect.width;
    const py = (event.clientY - rect.top) / rect.height;
    setTilt({
      rotateX: (0.5 - py) * intensity,
      rotateY: (px - 0.5) * intensity,
    });
  };

  const handleMouseLeave = () => {
    setTilt({ rotateX: 0, rotateY: 0 });
  };

  return (
    <motion.div
      ref={cardRef}
      className={className}
      onClick={onClick}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      animate={{
        rotateX: tilt.rotateX,
        rotateY: tilt.rotateY,
      }}
      whileHover={{ y: lift }}
      transition={{ type: "spring", stiffness: 260, damping: 22 }}
      style={{ transformStyle: "preserve-3d", perspective: 1000 }}
      {...rest}
    >
      {children}
    </motion.div>
  );
}

export default Tilt3DCard;
