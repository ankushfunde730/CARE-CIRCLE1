import React from "react";

export function BrandLogo({ size = 36 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 192 192" fill="none" aria-hidden="true">
      <rect width="192" height="192" rx="40" fill="#174C43" />
      <circle cx="96" cy="96" r="54" stroke="#E8F0EB" strokeWidth="11" />
      <circle cx="96" cy="42" r="11" fill="#E8F0EB" />
      <circle cx="143" cy="123" r="11" fill="#E8F0EB" />
      <circle cx="49" cy="123" r="11" fill="#E8F0EB" />
      <path
        d="M96 76C86 64 68 72 68 88C68 106 96 122 96 122C96 122 124 106 124 88C124 72 106 64 96 76Z"
        fill="#E8F0EB"
      />
    </svg>
  );
}
