/**
 * Bespoke 3D Claymorphism SVG Icons with warm studio lighting,
 * specular inner highlights, and consistent rounded clay depth.
 */

export function ClayShield3D({ size = 38 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="shieldClay" x1="10" y1="6" x2="38" y2="42" gradientUnits="userSpaceOnUse">
          <stop stopColor="#48B89F" />
          <stop offset="1" stopColor="#217864" />
        </linearGradient>
        <linearGradient id="shieldRim" x1="14" y1="8" x2="30" y2="26" gradientUnits="userSpaceOnUse">
          <stop stopColor="#FFFFFF" stopOpacity="0.65" />
          <stop offset="1" stopColor="#FFFFFF" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path
        d="M24 5.5L9.5 11.4v11.1c0 9.4 6.2 17.5 14.5 20.1 8.3-2.6 14.5-10.7 14.5-20.1V11.4L24 5.5Z"
        fill="url(#shieldClay)"
      />
      <path
        d="M24 7.2L11.2 12.4v9.8c0 8.2 5.4 15.4 12.8 17.9"
        stroke="url(#shieldRim)"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path
        d="M17.5 24.3l4.4 4.4 8.8-9.2"
        stroke="#FFF9F5"
        strokeWidth="3.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function ClayChart3D({ size = 38 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="bar1" x1="8" y1="22" x2="18" y2="39" gradientUnits="userSpaceOnUse">
          <stop stopColor="#F99F88" />
          <stop offset="1" stopColor="#D74732" />
        </linearGradient>
        <linearGradient id="bar2" x1="19" y1="12" x2="29" y2="39" gradientUnits="userSpaceOnUse">
          <stop stopColor="#58C5AC" />
          <stop offset="1" stopColor="#298C76" />
        </linearGradient>
        <linearGradient id="bar3" x1="30" y1="17" x2="40" y2="39" gradientUnits="userSpaceOnUse">
          <stop stopColor="#F7C572" />
          <stop offset="1" stopColor="#E9A345" />
        </linearGradient>
      </defs>
      <rect x="8" y="23" width="8.5" height="16" rx="4.25" fill="url(#bar1)" />
      <rect x="19.8" y="11" width="8.5" height="28" rx="4.25" fill="url(#bar2)" />
      <rect x="31.5" y="17" width="8.5" height="22" rx="4.25" fill="url(#bar3)" />
      <rect x="9.5" y="24.5" width="3" height="6" rx="1.5" fill="#FFF9F5" fillOpacity="0.45" />
      <rect x="21.3" y="12.5" width="3" height="8" rx="1.5" fill="#FFF9F5" fillOpacity="0.45" />
      <rect x="33" y="18.5" width="3" height="6" rx="1.5" fill="#FFF9F5" fillOpacity="0.45" />
    </svg>
  );
}

export function ClayBulb3D({ size = 38 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <defs>
        <radialGradient id="bulbClay" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(20 16) rotate(55) scale(20)">
          <stop stopColor="#FFE196" />
          <stop offset="0.6" stopColor="#E9A345" />
          <stop offset="1" stopColor="#C47B22" />
        </radialGradient>
      </defs>
      <path
        d="M24 7c-7.5 0-13.5 5.8-13.5 13 0 4.5 2.4 8.5 6 10.9.8.6 1.4 1.4 1.6 2.4l.4 2.2h11l.4-2.2c.2-1 .8-1.8 1.6-2.4 3.6-2.4 6-6.4 6-10.9C37.5 12.8 31.5 7 24 7Z"
        fill="url(#bulbClay)"
      />
      <ellipse cx="19" cy="15.5" rx="3.2" ry="5" transform="rotate(-22 19 15.5)" fill="#FFF9F5" fillOpacity="0.48" />
      <rect x="18.5" y="36" width="11" height="3.2" rx="1.6" fill="#6E463C" />
      <rect x="20" y="40" width="8" height="2.8" rx="1.4" fill="#51312B" />
    </svg>
  );
}

export function ClayTarget3D({ size = 38 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="targetOuter" x1="8" y1="8" x2="40" y2="40" gradientUnits="userSpaceOnUse">
          <stop stopColor="#F8957E" />
          <stop offset="1" stopColor="#D74732" />
        </linearGradient>
      </defs>
      <circle cx="24" cy="24" r="17" fill="url(#targetOuter)" />
      <circle cx="24" cy="24" r="11.5" fill="#FFF9F5" />
      <circle cx="24" cy="24" r="6" fill="url(#targetOuter)" />
      <circle cx="22.5" cy="22.5" r="2" fill="#FFF9F5" fillOpacity="0.65" />
    </svg>
  );
}

export function ClayDoc3D({ size = 38 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="docClay" x1="10" y1="6" x2="38" y2="42" gradientUnits="userSpaceOnUse">
          <stop stopColor="#FFFDFB" />
          <stop offset="1" stopColor="#E6F3EC" />
        </linearGradient>
      </defs>
      <rect x="10" y="6" width="28" height="36" rx="7" fill="url(#docClay)" stroke="#C8E6D5" strokeWidth="2" />
      <rect x="16" y="14" width="16" height="3.5" rx="1.75" fill="#298C76" />
      <rect x="16" y="21" width="16" height="3.2" rx="1.6" fill="#88746B" fillOpacity="0.45" />
      <rect x="16" y="27.5" width="11" height="3.2" rx="1.6" fill="#88746B" fillOpacity="0.45" />
      <circle cx="32" cy="34" r="7" fill="#298C76" />
      <path d="M29 34l2.1 2.1 4-4.2" stroke="#FFF9F5" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function ClaySparkle3D({ size = 26 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 36 36" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="sparkleClay" x1="6" y1="6" x2="30" y2="30" gradientUnits="userSpaceOnUse">
          <stop stopColor="#FFE08C" />
          <stop offset="1" stopColor="#E9A345" />
        </linearGradient>
      </defs>
      <path
        d="M18 3.5C19.2 12.1 23.9 16.8 32.5 18C23.9 19.2 19.2 23.9 18 32.5C16.8 23.9 12.1 19.2 3.5 18C12.1 16.8 16.8 12.1 18 3.5Z"
        fill="url(#sparkleClay)"
      />
    </svg>
  );
}

export function ClayBriefcase3D({ size = 38 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="briefClay" x1="8" y1="14" x2="40" y2="40" gradientUnits="userSpaceOnUse">
          <stop stopColor="#F68D74" />
          <stop offset="1" stopColor="#C93E2A" />
        </linearGradient>
      </defs>
      <path d="M18 13.5V11a3 3 0 0 1 3-3h6a3 3 0 0 1 3 3v2.5" stroke="#51312B" strokeWidth="3.2" strokeLinecap="round" />
      <rect x="7" y="14" width="34" height="25" rx="7" fill="url(#briefClay)" />
      <path d="M7 22c5.5 3 11.2 4.4 17 4.4S35.5 25 41 22" stroke="#FFD9BE" strokeOpacity="0.65" strokeWidth="2.2" />
      <rect x="20.5" y="22.5" width="7" height="6" rx="2.5" fill="#E9A345" />
    </svg>
  );
}
