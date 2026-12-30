type Picture = { kind: "binary"; data: string; media_type: string };

const isPicture = (item: unknown): item is Picture => {
  const { kind, media_type } = (item ?? {}) as Partial<Picture>;
  return kind === "binary" && (media_type === "image/png" || media_type === "image/jpeg");
};

/** Splits what a tool returned into its pictures, as addresses, and the rest. */
export function splitResult(result: unknown): { pictures: string[]; rest: unknown[] } {
  const items = Array.isArray(result) ? result : [result];
  const pictures = items.filter(isPicture);
  // An ordinary list stays in one piece.
  if (!pictures.length) return { pictures: [], rest: [result] };
  return {
    pictures: pictures.map(({ media_type, data }) => {
      // The server writes the kind of base64 meant for addresses.
      const base64 = data.replaceAll("-", "+").replaceAll("_", "/");
      return `data:${media_type};base64,${base64}`;
    }),
    rest: items.filter((item) => !isPicture(item)),
  };
}
