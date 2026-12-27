export function deriveFromEmail(email) {
  if (!email || typeof email !== "string") return "User";
  const local = email.split("@", 1)[0];
  if (!local) return "User";
  // strip +tag
  const beforeTag = local.split("+", 1)[0];
  if (!beforeTag) return "User";
  // uniform separators
  const normalized = beforeTag.replace(/_/g, ".");
  const parts = normalized.split(".").filter(Boolean);
  if (parts.length === 0) return "User";
  const out = parts.map((part) => {
    if (/^\d+$/.test(part)) return part;
    if (!/[a-zA-Z]/.test(part)) return part;
    return part.charAt(0).toUpperCase() + part.slice(1).toLowerCase();
  });
  const result = out.join(" ");
  if (result.length < 2) return "User";
  return result;
}

export function displayName(user) {
  if (!user) return "User";
  const fname = (user.full_name || "").trim();
  if (fname) return fname;
  return deriveFromEmail(user.email);
}

export function displayInitial(user) {
  const name = displayName(user);
  return (name.charAt(0) || "U").toUpperCase();
}

export default displayName;
