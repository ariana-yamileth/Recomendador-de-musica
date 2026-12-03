// Prueba de extremo a extremo de la interfaz: ejecuta index.html en jsdom contra el servidor de demostración.
// Uso: node ui.mjs URL_BASE CLAVE_API
import assert from "node:assert/strict";
import { JSDOM, VirtualConsole } from "jsdom";

const [base, CLAVE] = process.argv.slice(2);
const errores = [], llamadas = [];
const consola = new VirtualConsole();
consola.on("jsdomError", e => errores.push(e.message));
consola.on("error", m => errores.push(String(m)));

const dom = await JSDOM.fromURL(base + "/", {
  runScripts: "dangerously", resources: "usable", pretendToBeVisual: true, virtualConsole: consola,
  beforeParse(w) {
    w.fetch = (u, o = {}) => {       // registra cada llamada para poder comprobar qué envía la página
      llamadas.push({ url: String(u), method: o.method || "GET", headers: o.headers || {}, body: o.body });
      return fetch(new URL(u, base), o);
    };
    w.scrollTo = () => {}; w.confirm = () => true;
    w.matchMedia = () => ({ matches: false });
  },
});
const w = dom.window, d = w.document;
const $ = s => d.querySelector(s), $$ = s => [...d.querySelectorAll(s)];
const dormir = ms => new Promise(r => setTimeout(r, ms));
async function esperar(cond, desc, ms = 20000) {
  const t0 = Date.now();
  while (Date.now() - t0 < ms) { try { const v = cond(); if (v) return v; } catch {} await dormir(40); }
  throw new Error("Tiempo agotado esperando: " + desc);
}
const api = async ruta => (await fetch(base + ruta)).json();
const clic = el => el.click();
const boton = (sel, texto) => $$(sel + " button").find(b => b.textContent.trim() === texto);
const tecla = (el, key) => el.dispatchEvent(new w.KeyboardEvent("keydown", { key, bubbles: true }));
const texto = sel => ($(sel)?.textContent || "").replace(/\s+/g, " ").trim();

let fallos = 0;
async function paso(nombre, fn) {
  try { await fn(); console.log("  ✔", nombre); }
  catch (e) { fallos++; console.log("  ✘", nombre, "\n     ", e.message.split("\n")[0]); }
}

await esperar(() => texto("#estado").startsWith("Conectado"), "conexión con la API");
await esperar(() => $("#c-art").options.length > 1 && $("#crud-r table") && $("#top-r table"), "carga inicial");

console.log("\nAccesibilidad");
await paso("pestañas con roles ARIA, una sola seleccionada y paneles enlazados", () => {
  assert.equal($("#tabs").getAttribute("role"), "tablist");
  const tabs = $$("#tabs [role=tab]"); assert.equal(tabs.length, 7);
  assert.equal(tabs.filter(t => t.getAttribute("aria-selected") === "true").length, 1);
  assert.deepEqual(tabs.map(t => t.tabIndex), [0, -1, -1, -1, -1, -1, -1]);
  for (const t of tabs) {
    const p = d.getElementById(t.getAttribute("aria-controls"));
    assert.equal(p.getAttribute("role"), "tabpanel"); assert.equal(p.getAttribute("aria-labelledby"), t.id);
  }
});
await paso("flechas, Inicio y Fin mueven la selección (con vuelta al final)", () => {
  const sel = () => $("#tabs [aria-selected=true]").dataset.k;
  $("#tab-inicio").focus(); tecla($("#tab-inicio"), "ArrowRight"); assert.equal(sel(), "top");
  tecla(d.activeElement, "End"); assert.equal(sel(), "crud");
  tecla(d.activeElement, "ArrowRight"); assert.equal(sel(), "inicio");
  tecla(d.activeElement, "ArrowLeft"); assert.equal(sel(), "crud");
  tecla(d.activeElement, "Home"); assert.equal(sel(), "inicio");
});
await paso("enlace para saltar al contenido, estado y anuncios para lectores de pantalla", () => {
  assert.equal($(".saltar").getAttribute("href"), "#contenido"); assert.ok(d.getElementById("contenido"));
  assert.equal($("#estado").getAttribute("role"), "status");
  assert.equal($("#anuncios").getAttribute("aria-live"), "polite");
});
await paso("las tablas tienen título y encabezados con scope", () => {
  assert.ok(texto("#top-r caption").length > 0);
  const ths = $$("#top-r th"); assert.ok(ths.length > 0 && ths.every(t => t.getAttribute("scope") === "col"));
});
await paso("sin dependencias externas (fuentes, scripts ni peticiones a otros sitios)", () => {
  assert.equal($$("link[href^=http], script[src^=http]").length, 0);
  assert.ok(llamadas.every(l => l.url.startsWith("/")), "hay peticiones a otros hosts");
});

console.log("\nBucle escuchar → calificar → recomendaciones nuevas");
clic($("#tab-rec")); $("#rec-id").value = "1";
clic(boton("#rec", "Recomendar"));
await esperar(() => $$("#rec-r [data-accion=escuchar]").length >= 5, "tabla de recomendaciones");
let primera, segunda, antes;
await paso("las recomendaciones traen calificación, 'Escuchar' y 'También escucharon' en cada fila", () => {
  const filas = $$("#rec-r tr").slice(1);
  assert.ok(filas.length >= 5);
  for (const f of filas) {
    assert.equal(f.querySelectorAll("select option").length, 5);
    assert.ok(f.querySelector("[data-accion=escuchar]") && f.querySelector("[data-accion=tambien]"));
    assert.match(f.querySelector("select").getAttribute("aria-label"), /^Calificación para /);
  }
  const bs = $$("#rec-r [data-accion=escuchar]");
  primera = { id: bs[0].dataset.id, titulo: bs[0].dataset.titulo }; segunda = { id: bs[1].dataset.id, titulo: bs[1].dataset.titulo };
  assert.match(texto("#rec-r .usr"), /Géneros favoritos/);
});
await paso("sin clave de API el intento falla con un aviso claro y nada cambia", async () => {
  antes = (await api("/api/salud")).documentos.reproducciones;
  clic($$("#rec-r [data-accion=escuchar]")[0]);
  await esperar(() => $("#rec-msg").classList.contains("err"), "mensaje de error");
  assert.match(texto("#rec-msg"), /Clave de API/); assert.equal($("#rec-msg").getAttribute("role"), "alert");
  assert.equal((await api("/api/salud")).documentos.reproducciones, antes);
  assert.equal($$("#rec-r [data-accion=escuchar]")[0].disabled, false);
});
await paso("con clave: se guarda la calificación elegida, se envía el header y la canción sale de la lista", async () => {
  $("#clave-api").value = CLAVE;
  const fila = $$("#rec-r [data-accion=escuchar]")[0].closest("tr"); fila.querySelector("select").value = "2";
  clic(fila.querySelector("[data-accion=escuchar]"));
  await esperar(() => $("#rec-msg").classList.contains("ok"), "confirmación");
  assert.match(texto("#rec-msg"), new RegExp("Guardado en Atlas.*" + "2 ★"));
  const post = llamadas.filter(l => l.method === "POST" && l.url === "/api/reproducciones").at(-1);
  assert.deepEqual(JSON.parse(post.body), { usuario_id: 1, cancion_id: Number(primera.id), calificacion: 2 });
  assert.equal(post.headers["X-API-Key"], CLAVE);
  assert.equal((await api("/api/salud")).documentos.reproducciones, antes + 1);
  assert.ok(!$$("#rec-r [data-accion=escuchar]").some(b => b.dataset.id === primera.id), "la canción escuchada sigue recomendándose");
  assert.ok($$("#rec-r [data-accion=escuchar]").length >= 5, "la lista no se rellenó de nuevo");
  const ids = (await api("/api/recomendaciones/1")).map(r => String(r.cancion_id));
  assert.ok(!ids.includes(primera.id));
});
await paso("'También escucharon' navega a la otra pestaña, muestra la canción y mueve el foco", async () => {
  const b = $$("#rec-r [data-accion=tambien]")[0]; const id = b.dataset.id;
  clic(b);
  await esperar(() => $("#tam-r table"), "resultado de 'también escucharon'");
  assert.ok($("#tam").classList.contains("on")); assert.equal($("#tab-tam").getAttribute("aria-selected"), "true");
  assert.equal($("#tam-id").value, id); assert.match(texto("#tam-r .usr"), /\d{4}$/);
  assert.equal(d.activeElement, $("#tam h2"));
});
await paso("una canción inexistente muestra un error legible con role=alert", async () => {
  $("#tam-id").value = "99999"; clic(boton("#tam", "Buscar"));
  await esperar(() => $("#tam-r .msg.err"), "error");
  assert.match(texto("#tam-r .msg.err"), /no existe/); assert.equal($("#tam-r .msg.err").getAttribute("role"), "alert");
});

console.log("\nCRUD: selector de artistas y paginación");
clic($("#tab-crud"));
await paso("los artistas se eligen por nombre (mismo orden que la API) en el CRUD y en la pestaña Artistas", async () => {
  const api_ = await api("/api/artistas");
  for (const id of ["#c-art", "#art-id"]) {
    assert.equal($(id).tagName, "SELECT");
    assert.deepEqual([...$(id).options].map(o => o.textContent), api_.map(a => a.nombre));
    assert.deepEqual([...$(id).options].map(o => Number(o.value)), api_.map(a => a._id));
  }
});
const primeraFila = () => Number($$("#crud-r tr")[1].querySelector("td").textContent);
await paso("paginación: página 1 de N, Siguiente/Anterior y botones deshabilitados en los extremos", async () => {
  const total = (await api("/api/canciones?limite=1")).total, paginas = Math.ceil(total / 15);
  assert.match(texto("#crud-r .pag"), new RegExp(`Página 1 de ${paginas}`));
  assert.equal(boton("#crud-r", "← Anterior").disabled, true);
  assert.equal(primeraFila(), 1); assert.equal($$("#crud-r tr").length - 1, 15);
  clic(boton("#crud-r", "Siguiente →"));
  await esperar(() => texto("#crud-r .pag").includes("Página 2"), "página 2");
  assert.equal(primeraFila(), 16); assert.equal(boton("#crud-r", "← Anterior").disabled, false);
  clic(boton("#crud-r", "← Anterior"));
  await esperar(() => texto("#crud-r .pag").includes("Página 1 de"), "volver a la página 1");
  assert.equal(primeraFila(), 1);
});
await paso("ir a la última página deshabilita 'Siguiente' y muestra el resto de canciones", async () => {
  const total = (await api("/api/canciones?limite=1")).total, paginas = Math.ceil(total / 15);
  for (let i = 1; i < paginas; i++) { clic(boton("#crud-r", "Siguiente →")); await esperar(() => texto("#crud-r .pag").includes(`Página ${i + 1} `), "avanzar"); }
  assert.equal(boton("#crud-r", "Siguiente →").disabled, true);
  assert.equal($$("#crud-r tr").length - 1, total - 15 * (paginas - 1));
});
await paso("filtrar reinicia a la página 1 y un filtro sin resultados lo dice (sin mensaje de reproducciones)", async () => {
  $("#f-g").value = "Jazz"; clic(boton("#crud", "Filtrar"));
  await esperar(() => texto("#crud-r .vacio").includes("página 1 de 1"), "filtro por género");
  const col = $$("#crud-r th").findIndex(t => t.textContent === "Género");
  assert.ok(col >= 0 && $$("#crud-r tr").slice(1).every(f => f.children[col].textContent === "Jazz"));
  assert.equal($("#crud-r .pag"), null);
  $("#f-g").value = ""; $("#f-q").value = "zzzz-no-existe"; clic(boton("#crud", "Filtrar"));
  await esperar(() => texto("#crud-r").includes("No hay canciones"), "sin resultados");
  assert.ok(!texto("#crud-r").includes("reproducciones"));
  $("#f-q").value = ""; clic(boton("#crud", "Filtrar")); await esperar(() => $("#crud-r table"), "limpiar filtro");
});

console.log("\nCRUD: crear, editar y eliminar (y seguridad del HTML generado)");
const TITULO_XSS = `"><img src=x onerror="window.__xss=1"> <b>negrita</b>`;
let nuevaId;
await paso("crear sin clave falla con aviso; con clave se crea eligiendo el artista por nombre", async () => {
  $("#f-g").value = ""; $("#f-q").value = ""; $("#clave-api").value = "";
  $("#c-titulo").value = TITULO_XSS; $("#c-art").selectedIndex = 2; $("#c-gen").value = "Rock";
  clic($("#c-guardar")); await esperar(() => $("#crud-msg").classList.contains("err"), "error sin clave");
  assert.match(texto("#crud-msg"), /Clave de API/); assert.equal($("#crud-msg").getAttribute("role"), "alert");
  $("#clave-api").value = CLAVE; clic($("#c-guardar"));
  await esperar(() => texto("#crud-msg").startsWith("Creada"), "creada");
  const artistaElegido = $("#c-art").options[2];
  $("#f-q").value = "onerror"; clic(boton("#crud", "Filtrar")); await esperar(() => $$("#crud-r tr").length === 2, "fila nueva");
  const cancion = (await api("/api/canciones?q=onerror")).items[0]; nuevaId = cancion._id;
  assert.equal(cancion.artista_id, Number(artistaElegido.value)); assert.equal(cancion.titulo, TITULO_XSS);
});
await paso("un título malicioso se muestra como texto: no crea elementos ni ejecuta código", () => {
  assert.equal($$("img").length, 0); assert.equal($$("#crud-r b").length, 0); assert.equal(w.__xss, undefined);
  assert.equal($$("#crud-r tr")[1].children[1].textContent, TITULO_XSS);
  assert.equal($("[data-accion=borrar]").getAttribute("aria-label"), "Eliminar " + TITULO_XSS);
});
await paso("editar rellena el formulario (incluido el artista) y guarda los cambios", async () => {
  clic($("[data-accion=editar]"));
  assert.equal($("#c-titulo").value, TITULO_XSS); assert.equal($("#c-guardar").textContent, "Guardar cambios #" + nuevaId);
  $("#c-titulo").value = "Editada por la prueba e2e"; clic($("#c-guardar"));
  await esperar(() => texto("#crud-msg").startsWith("Actualizada"), "actualizada");
  assert.equal((await api("/api/canciones/" + nuevaId)).titulo, "Editada por la prueba e2e");
});
await paso("eliminar borra la canción y avisa cuántas reproducciones se eliminaron", async () => {
  $("#f-q").value = "Editada por la prueba"; clic(boton("#crud", "Filtrar")); await esperar(() => $$("#crud-r tr").length === 2, "fila");
  clic($("[data-accion=borrar]")); await esperar(() => texto("#crud-msg").startsWith("Eliminada"), "eliminada");
  assert.equal((await fetch(base + "/api/canciones/" + nuevaId)).status, 404);
});

console.log("\nGeneral");
await paso("no hubo errores de JavaScript en la consola durante toda la prueba", () => assert.deepEqual(errores, []));

console.log(fallos ? `\n${fallos} comprobación(es) fallaron` : "\nTodas las comprobaciones de la interfaz pasaron");
w.close(); process.exit(fallos ? 1 : 0);
