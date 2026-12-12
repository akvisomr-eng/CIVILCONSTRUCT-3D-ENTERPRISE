/**
 * Flatten a Vite ESM build into ONE classic script for jsdom.
 *
 * jsdom does not execute `<script type="module">` and cannot fetch the lazy
 * chunks Vite emits for dynamic `import()`. So every JS chunk is concatenated,
 * with each chunk wrapped in its own IIFE scope (minified names like `ve` are
 * only unique *within* a chunk, so a flat concatenation would collide).
 *
 * Inside a chunk, imports become destructuring of the dependency chunk's
 * exports object, and exports are collected into that chunk's return value.
 *
 * This changes ONLY how the test loads the code. The production build keeps its
 * real code-splitting, so a regression in splitting is still observable.
 */

/** Deterministic identifier for a chunk filename. */
export function chunkScope(file) {
  return `__chunk_${file.replace(/[^A-Za-z0-9_]/g, "_")}`;
}

/**
 * Flatten one chunk into `var <scope> = (function(){ ... return {...}; })();`
 */
export function flattenChunk(source, scope) {
  const assigned = [];
  let out = source;

  // export { a, b as c };
  out = out.replace(/export\s*\{([^}]*)\}\s*;?/g, (_, inner) => {
    for (const part of inner.split(",")) {
      const seg = part.trim();
      if (!seg) continue;
      const m = seg.match(/^(\S+)(?:\s+as\s+(\S+))?$/);
      if (!m) continue;
      const [, local, alias] = m;
      assigned.push(`${alias ?? local}: ${local}`);
    }
    return "";
  });

  // export default ...
  out = out.replace(/export\s+default\s+/g, "const __default__ = ");
  // export const/let/var/function/class ...
  out = out.replace(/export\s+(const|let|var|function|class)\s+/g, "$1 ");

  // Relative specifiers -> chunk scope identifiers.
  out = out.replace(/from\s*["']\.\/([^"']+)["']/g, (_, spec) => `from ${chunkScope(spec)}`);
  out = out.replace(/^import\s*["']\.\/([^"']+)["']\s*;?\s*$/gm, (_, spec) => `${chunkScope(spec)};`);
  // Bare relative dynamic imports: import("./x.js")
  out = out.replace(
    /import\s*\(\s*["']\.\/([^"']+)["']\s*\)/g,
    (_, spec) => `Promise.resolve(${chunkScope(spec)})`,
  );

  // Remaining ESM imports -> destructuring (specifiers are plain identifiers now).
  out = out.replace(
    /import\s*\{([^}]*)\}\s*from\s*([A-Za-z0-9_$]+)\s*;?/g,
    (_, names, mod) => `const {${names.replace(/\s+as\s+/g, ": ")}} = ${mod};`,
  );
  out = out.replace(
    /import\s+([A-Za-z0-9_$]+)\s+from\s*([A-Za-z0-9_$]+)\s*;?/g,
    (_, name, mod) => `const ${name} = ${mod}.default;`,
  );
  out = out.replace(
    /import\s*\*\s*as\s+([A-Za-z0-9_$]+)\s+from\s*([A-Za-z0-9_$]+)\s*;?/g,
    (_, name, mod) => `const ${name} = ${mod};`,
  );

  // Already-rewritten dynamic imports.
  out = out.replace(/import\s*\(\s*([A-Za-z0-9_$]+)\s*\)/g, (_, mod) => `Promise.resolve(${mod})`);

  const returns = assigned.length ? `{${assigned.join(", ")}}` : "{}";
  // WAJIB `var`, bukan `const`/`let`: entry chunk Vite juga memakai `var`
  // setara (IIFE di level atas), tetapi chunk LAZY memakai `var` untuk
  // mengekspor dirinya. Bila pembungkus di sini `const`, chunk yang di-emit
  // belakangan tidak dapat melihat modul sebelumnya di satu scope eval.
  return `var ${scope} = (function () {\n${out}\nreturn ${returns};\n})();\n`;
}

/**
 * Order chunks so a module is emitted after the chunks it imports from.
 * Cycles (the lazy viewport imports back from the entry) are broken by
 * emitting whichever module is already on the stack.
 */
export function orderChunks(files, readFile) {
  const sources = new Map(files.map((f) => [f, readFile(f)]));
  const deps = new Map();
  const runtimeOnly = new Set();
  for (const [file, src] of sources) {
    const found = new Set();
    for (const m of src.matchAll(/from\s*["']\.\/([^"']+)["']/g)) found.add(m[1]);
    // Impor DINAMIS sengaja TIDAK dihitung sebagai dependensi urutan.
    // `import("./X")` berarti X dimuat SAAT DIBUTUHKAN, bukan sebelum modul
    // ini. Menjadikannya prasyarat membuat chunk lazy dievaluasi lebih dulu
    // dan gagal karena entry belum ada — kegagalan yang hanya muncul di
    // bundel uji, tidak di produksi.
    for (const m of src.matchAll(/import\s*\(\s*["']\.\/([^"']+)["']\s*\)/g)) {
      runtimeOnly.add(m[1]);
    }
    deps.set(file, [...found].filter((d) => sources.has(d) && !runtimeOnly.has(d)));
  }

  const ordered = [];
  const done = new Set();
  const onStack = new Set();
  const visit = (file) => {
    if (done.has(file) || onStack.has(file)) return;
    onStack.add(file);
    for (const dep of deps.get(file) ?? []) visit(dep);
    onStack.delete(file);
    done.add(file);
    ordered.push(file);
  };
  files.forEach(visit);
  return ordered;
}

/** Build a single classic script from all chunk files. */
export function buildBundle(files, readFile) {
  const ordered = orderChunks(files, readFile);
  return {
    ordered,
    code: ordered.map((f) => flattenChunk(readFile(f), chunkScope(f))).join("\n"),
  };
}
