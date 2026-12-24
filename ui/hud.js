'use strict';
// Ventana de Jarvis. Python manda eventos por /eventos y esta página le contesta por /enviar, /accion y /pantalla.

const token = new URLSearchParams(location.search).get('t') || '';
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const app = $('#app');
const lista = $('#mensajes');
const entrada = $('#entrada');
const video = $('#video');

let info = {};

// ---------- Íconos (trazos sobre 24×24)

const ICONOS = {
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/>',
  'mic-off': '<path d="M15 9.5V6a3 3 0 0 0-5.6-1.5M9 9v2a3 3 0 0 0 4.6 2.5M18.5 11a6.5 6.5 0 0 1-1 3.4M5.5 11a6.5 6.5 0 0 0 10.4 5.2M12 17.5V21M8.5 21h7M4 4l16 16"/>',
  auriculares: '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect x="3" y="14" width="4.5" height="7" rx="1.8"/><rect x="16.5" y="14" width="4.5" height="7" rx="1.8"/>',
  'auriculares-off': '<path d="M4 15v-3a8 8 0 0 1 12.7-6.5M19.5 9.5c.3.8.5 1.6.5 2.5v3"/><rect x="3" y="14" width="4.5" height="7" rx="1.8"/><rect x="16.5" y="14" width="4.5" height="7" rx="1.8"/><path d="M3 3l18 18"/>',
  pantalla: '<rect x="2.5" y="4" width="19" height="13" rx="2"/><path d="M8 21h8M12 17v4M9 11.5l3-3 3 3M12 8.5V14"/>',
  colgar: '<path fill="currentColor" stroke="none" d="M3.2 14.6c4.9-4.4 12.7-4.4 17.6 0 .5.5.5 1.2.1 1.7l-1.6 1.8c-.4.4-1 .5-1.5.2l-2.4-1.4a1.2 1.2 0 0 1-.6-1.2l.2-1.6a12 12 0 0 0-6 0l.2 1.6c.1.5-.2 1-.6 1.2l-2.4 1.4c-.5.3-1.1.2-1.5-.2l-1.6-1.8c-.4-.5-.4-1.2.1-1.7z"/>',
  telefono: '<path d="M5 4h3.5l1.8 4.5-2.3 1.4a11 11 0 0 0 6.1 6.1l1.4-2.3L20 15.5V19a1.5 1.5 0 0 1-1.6 1.5A16.5 16.5 0 0 1 3.5 5.6 1.5 1.5 0 0 1 5 4z"/>',
  altavoz: '<path d="M4 9.5v5h3.5L12 18V6L7.5 9.5z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
  chat: '<path d="M4 5.5h16v10.5H10l-4.5 3.5V16H4z"/>',
  ajustes: '<path d="M4 7h9M17 7h3M4 12h3M11 12h9M4 17h11M19 17h1"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="17" r="2"/>',
  enviar: '<path d="M4.5 12 20 4.5 15.5 20l-3-6.5zM12.5 13.5 20 4.5"/>',
  cerrar: '<path d="M7 7l10 10M17 7 7 17"/>',
  ojo: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
  rayo: '<path d="M13 3 5 13.5h6L10 21l8-10.5h-6z"/>',
  carpeta: '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5h4.2l2 2.2h8.8A1.5 1.5 0 0 1 21 8.7v9.8a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/>',
  'carpeta-abrir': '<path d="M3 18.5V6.5A1.5 1.5 0 0 1 4.5 5h4.2l2 2.2h7.8A1.5 1.5 0 0 1 20 8.7V10"/><path d="M3 18.5 5.6 11.5a1.5 1.5 0 0 1 1.4-1h13.6a1 1 0 0 1 .9 1.4L19 18.6a1.5 1.5 0 0 1-1.4.9H4.5A1.5 1.5 0 0 1 3 18.5z"/>',
  archivo: '<path d="M6 3h8l4 4v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M14 3v4h4"/>',
  flecha: '<path d="m9.5 6 6 6-6 6"/>',
  'flecha-abajo': '<path d="m6 9.5 6 6 6-6"/>',
  codigo: '<path d="m8.5 7-5 5 5 5M15.5 7l5 5-5 5"/>',
};

const icono = (nombre) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONOS[nombre]}</svg>`;

function crear(etiqueta, clase, texto) {
  const el = document.createElement(etiqueta);
  if (clase) el.className = clase;
  if (texto !== undefined) el.textContent = texto;
  return el;
}

// ---------- Hablar con Python

function post(ruta, datos) {
  return fetch(ruta, {
    method: 'POST',
    headers: { 'X-Jarvis': token, 'Content-Type': 'application/json' },
    body: JSON.stringify(datos),
  }).catch(() => {});
}
const accion = (nombre, valor = null) => post('/accion', { accion: nombre, valor });

function conectar() {
  const fuente = new EventSource(`/eventos?t=${encodeURIComponent(token)}`);
  fuente.onopen = () => {
    $('#desconectado').hidden = true;
    app.classList.remove('caido');
  };
  fuente.onerror = () => {
    $('#desconectado').hidden = false;
    app.classList.add('caido');
  };
  fuente.onmessage = (e) => {
    const evento = JSON.parse(e.data);
    MANEJADORES[evento.tipo]?.(evento);
  };
}

// ---------- Estado de la llamada

const ESTADOS = {
  iniciando: 'Iniciando sistemas',
  inactivo: 'Disponible',
  escuchando: 'Escuchando',
  transcribiendo: 'Entendiendo lo que dijiste',
  pensando: 'Pensando',
  hablando: 'Hablando',
  confirmando: 'Esperando tu confirmación',
  mic_apagado: 'Tu micrófono está silenciado',
  sin_mic: 'Sin micrófono: escribile por el chat',
};

function ponerEstado({ clave }) {
  app.dataset.estado = clave;
  $('#estado-texto').textContent = ESTADOS[clave] || clave;
  if (clave !== 'hablando') voz = null;
}

const corto = (modelo) => (modelo || '').split('/').pop();

// ---------- Sonidos de la llamada (sintetizados: no hay archivos de audio)

let audio = null;
const SONIDO_ENTRAR = [[523.25, 0, 0.32], [659.25, 0.09, 0.32], [987.77, 0.18, 0.6]]; // do, mi, si: sube
const SONIDO_SALIR = [[880, 0, 0.3], [659.25, 0.1, 0.3], [440, 0.2, 0.55]]; // baja

function prepararAudio() {
  try {
    audio ??= new AudioContext(); // se crea con un clic: si no, el navegador no deja sonar
    audio.resume();
  } catch {}
}

function sonar(notas) {
  if (!audio) return;
  const inicio = audio.currentTime + 0.03;
  for (const [frecuencia, desde, dura] of notas) {
    for (const [tipo, volumen, multiplo] of [['sine', 0.16, 1], ['triangle', 0.035, 2]]) {
      const oscilador = audio.createOscillator();
      const ganancia = audio.createGain();
      oscilador.type = tipo;
      oscilador.frequency.value = frecuencia * multiplo;
      ganancia.gain.setValueAtTime(0, inicio + desde);
      ganancia.gain.linearRampToValueAtTime(volumen, inicio + desde + 0.012);
      ganancia.gain.exponentialRampToValueAtTime(0.0008, inicio + desde + dura);
      oscilador.connect(ganancia).connect(audio.destination);
      oscilador.start(inicio + desde);
      oscilador.stop(inicio + desde + dura + 0.05);
    }
  }
}

function aplicarInfo(datos) {
  if (info.en_llamada !== undefined && info.en_llamada !== datos.en_llamada) {
    sonar(datos.en_llamada ? SONIDO_ENTRAR : SONIDO_SALIR);
  }
  info = datos;
  const usuario = datos.usuario || 'Vos';
  $$('[data-usuario]').forEach((el) => (el.textContent = usuario));
  $$('[data-inicial]').forEach((el) => (el.textContent = usuario.trim().charAt(0).toUpperCase()));
  $('#modelo').textContent = corto(datos.modelo);
  app.classList.toggle('en-llamada', datos.en_llamada);
  app.classList.toggle('mic-apagado', !datos.mic);

  const sinOido = datos.oido === 'no';
  $$('[data-accion="mic"]').forEach((b) => {
    b.dataset.apagado = !datos.mic;
    b.innerHTML = icono(datos.mic ? 'mic' : 'mic-off');
    b.title = datos.mic ? 'Silenciar micrófono (Ctrl+Shift+M)' : 'Activar micrófono (Ctrl+Shift+M)';
    b.disabled = sinOido;
  });
  $$('[data-accion="sordo"]').forEach((b) => {
    b.dataset.apagado = datos.sordo;
    b.innerHTML = icono(datos.sordo ? 'auriculares-off' : 'auriculares');
    b.title = datos.sordo ? 'Dejar de ensordecer: Jarvis vuelve a hablar' : 'Ensordecer: Jarvis no habla (Ctrl+Shift+D)';
    b.disabled = !datos.voz;
  });

  let estadoUsuario = 'En línea';
  if (datos.en_llamada) {
    if (sinOido) estadoUsuario = 'Sin micrófono';
    else if (datos.oido === 'cargando') estadoUsuario = 'Preparando micrófono…';
    else if (datos.oido === 'error') estadoUsuario = 'Falló el micrófono';
    else estadoUsuario = datos.mic ? 'En llamada' : 'Silenciado';
  }
  $('#estado-usuario').textContent = estadoUsuario;

  if (datos.compartiendo && !flujo) accion('compartir', false); // la ventana se recargó y se cortó lo que compartías

  if (!$('#ajustes').open) {
    const selector = $('#sel-microfono');
    selector.replaceChildren(...(datos.microfonos || []).map((n) => new Option(n, n, false, n === datos.microfono)));
    selector.disabled = !(datos.microfonos || []).length;
  }
  $('#ayuda-modelos').textContent = datos.vision
    ? `Charla: ${corto(datos.modelo)}. Para ver tu pantalla: ${corto(datos.modelo_vision)}.`
    : `Charla: ${corto(datos.modelo)}. Para ver tu pantalla falta un modelo con visión (ollama pull ${datos.modelo_vision || 'qwen3.5:9b'}).`;
}

// ---------- Chat

const NOMBRES_HERRAMIENTAS = {
  abrir: 'Abrir', buscar_archivos: 'Buscar archivos', multimedia: 'Multimedia', energia: 'Energía',
  ejecutar_powershell: 'PowerShell', buscar_web: 'Búsqueda web', leer_pagina: 'Leer página',
  clima: 'Clima', recordar: 'Memoria', olvidar: 'Olvidar', crear_recordatorio: 'Recordatorio nuevo',
  ver_recordatorios: 'Ver recordatorios', cancelar_recordatorio: 'Cancelar recordatorio',
  leer_archivo: 'Leer archivo', editar_archivo: 'Editar archivo', crear_archivo: 'Crear archivo',
};
const DE_ARCHIVOS = new Set(['leer_archivo', 'editar_archivo', 'crear_archivo']);
const confirmaciones = new Map();
let ultimoAutor = null; // para agrupar mensajes seguidos de la misma persona, como Discord

function agregar(el, agrupable = false) {
  const alFondo = lista.scrollHeight - lista.scrollTop - lista.clientHeight < 120;
  lista.append(el);
  if (!agrupable) ultimoAutor = null;
  if (alFondo) lista.scrollTop = lista.scrollHeight;
}

function conEnlaces(texto) {
  const fragmento = document.createDocumentFragment();
  let desde = 0;
  for (const coincidencia of texto.matchAll(/https?:\/\/[^\s)>\]]+/g)) {
    fragmento.append(texto.slice(desde, coincidencia.index));
    const enlace = crear('a', '', coincidencia[0]);
    enlace.href = coincidencia[0];
    enlace.addEventListener('click', (e) => {
      e.preventDefault();
      accion('abrir_enlace', coincidencia[0]);
    });
    fragmento.append(enlace);
    desde = coincidencia.index + coincidencia[0].length;
  }
  fragmento.append(texto.slice(desde));
  return fragmento;
}

// Lo poco de markdown que usan los modelos: bloques ```código```, `código` y **negrita**.
function formatear(texto) {
  const fragmento = document.createDocumentFragment();
  const partes = texto.split(/```[\w+-]*\n?([\s\S]*?)```/g); // las impares son el código de los bloques
  partes.forEach((parte, i) => {
    if (i % 2) {
      fragmento.append(crear('pre', 'codigo', parte.replace(/\n+$/, '')));
      return;
    }
    if (i > 0) parte = parte.replace(/^\n+/, '');
    if (i < partes.length - 1) parte = parte.replace(/\n+$/, '');
    for (const trozo of parte.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/g)) {
      if (/^`[^`]+`$/.test(trozo)) fragmento.append(crear('code', '', trozo.slice(1, -1)));
      else if (/^\*\*[^*]+\*\*$/.test(trozo)) fragmento.append(crear('b', '', trozo.slice(2, -2)));
      else fragmento.append(conEnlaces(trozo));
    }
  });
  return fragmento;
}

function mensaje({ quien, texto, hora }) {
  if (quien === 'sistema' || quien === 'error') {
    agregar(crear('li', quien, texto));
    return;
  }
  const li = crear('li', 'msj');
  li.dataset.quien = quien;
  if (ultimoAutor === quien) li.classList.add('seguido');
  const avatar = crear('span', `av ${quien}`, quien === 'vos' ? (info.usuario || 'Vos').charAt(0).toUpperCase() : '');
  const cabeza = crear('div', 'msj-cabeza');
  cabeza.append(crear('span', 'msj-nombre', quien === 'jarvis' ? 'Jarvis' : info.usuario || 'Vos'), crear('span', 'msj-hora', hora));
  const cuerpo = crear('div', 'msj-texto');
  cuerpo.append(formatear(texto));
  li.append(avatar, cabeza, cuerpo);
  agregar(li, true);
  ultimoAutor = quien;
}

function herramienta({ nombre, detalle }) {
  const li = crear('li', 'accion');
  li.innerHTML = icono('rayo');
  const texto = crear('span');
  if (DE_ARCHIVOS.has(nombre)) detalle = rutaCorta(detalle);
  const recortado = detalle.length > 140 ? `${detalle.slice(0, 140)}…` : detalle;
  texto.append(crear('b', '', NOMBRES_HERRAMIENTAS[nombre] || nombre), recortado ? `: ${recortado}` : '');
  li.append(texto);
  agregar(li);
}

function pedirConfirmacion({ id, pregunta, detalle }) {
  const li = crear('li', 'confirmacion');
  li.append(crear('p', '', pregunta));
  if (detalle.startsWith('--- ')) {
    // Un cambio en un archivo: líneas que se agregan en verde, las que se van en rojo.
    const pre = crear('pre', 'diferencias');
    for (const linea of detalle.split('\n').slice(2)) {
      const clase = linea.startsWith('+') ? 'mas' : linea.startsWith('-') ? 'menos' : linea.startsWith('@@') ? 'arroba' : '';
      pre.append(crear('span', clase, `${linea}\n`));
    }
    li.append(pre);
  } else if (detalle) {
    li.append(crear('pre', '', detalle));
  }
  const botones = crear('div', 'confirmacion-botones');
  const si = crear('button', 'si', 'Sí, hacelo');
  const no = crear('button', 'no', 'No');
  for (const [boton, valor] of [[si, true], [no, false]]) {
    boton.type = 'button';
    boton.addEventListener('click', () => {
      si.disabled = no.disabled = true;
      accion('confirmar', valor);
    });
  }
  botones.append(si, no);
  li.append(botones);
  confirmaciones.set(id, li);
  agregar(li);
  si.focus({ preventScroll: true });
}

function confirmado({ id, respuesta }) {
  const li = confirmaciones.get(id);
  if (!li) return;
  const resultado = { true: 'Confirmaste.', false: 'Cancelaste.', null: 'Sin respuesta en un minuto: no se hizo.' }[respuesta];
  li.querySelector('.confirmacion-botones')?.replaceWith(crear('p', 'confirmacion-resultado', resultado));
}

function resultado({ rutas }) {
  const li = crear('li', 'resultados');
  for (const ruta of rutas) {
    const boton = crear('button', 'resultado', ruta);
    boton.type = 'button';
    boton.title = 'Abrir en el panel de archivos';
    boton.addEventListener('click', () => {
      verVista('archivos');
      accion('abrir_ruta', ruta);
    });
    li.append(boton);
  }
  agregar(li);
}

let alDia = false; // false mientras llega lo repetido de una reconexión

function reiniciarChat() {
  lista.replaceChildren();
  confirmaciones.clear();
  ultimoAutor = null;
  alDia = false;
}

// ---------- Vistas: la llamada o los archivos

function verVista(vista) {
  app.dataset.vista = vista;
  const archivos = vista === 'archivos';
  $('#titulo-vista').textContent = archivos ? 'Archivos' : 'Llamada con Jarvis';
  $('#icono-vista').innerHTML = icono(archivos ? 'carpeta' : 'altavoz');
  $('#canal-llamada').toggleAttribute('aria-current', !archivos);
  $('#canal-archivos').toggleAttribute('aria-current', archivos);
}

// ---------- Archivos, como el explorador de VS Code

const arbol = new Map(); // carpeta -> sus entradas
const desplegadas = new Set();
let espacio = '';
let abierto = '';

function espacioEvento({ ruta, nombre }) {
  espacio = ruta;
  arbol.clear();
  desplegadas.clear();
  $('#espacio-nombre').textContent = nombre;
  $('#espacio-nombre').title = ruta;
  accion('listar', ruta);
}

function carpetaEvento({ ruta, entradas }) {
  arbol.set(ruta, entradas);
  if (ruta === espacio || desplegadas.has(ruta)) dibujarArbol();
}

function dibujarArbol() {
  const raiz = $('#arbol');
  const desplazamiento = raiz.scrollTop;
  raiz.replaceChildren(...nodos(espacio, 0));
  raiz.scrollTop = desplazamiento;
}

function nodos(carpeta, nivel) {
  return (arbol.get(carpeta) || []).map((entrada) => {
    const li = crear('li');
    const boton = crear('button', `nodo${entrada.carpeta ? ' es-carpeta' : ''}${entrada.ruta === abierto ? ' activo' : ''}`);
    boton.type = 'button';
    boton.style.setProperty('--nivel', nivel);
    boton.title = entrada.ruta;
    boton.innerHTML = icono(entrada.carpeta ? (desplegadas.has(entrada.ruta) ? 'flecha-abajo' : 'flecha') : 'archivo');
    boton.append(crear('span', '', entrada.nombre));
    boton.addEventListener('click', () => (entrada.carpeta ? plegarODesplegar(entrada.ruta) : accion('abrir_archivo', entrada.ruta)));
    li.append(boton);
    if (entrada.carpeta && desplegadas.has(entrada.ruta)) {
      const hijos = crear('ul');
      hijos.append(...nodos(entrada.ruta, nivel + 1));
      li.append(hijos);
    }
    return li;
  });
}

function plegarODesplegar(ruta) {
  if (desplegadas.has(ruta)) {
    desplegadas.delete(ruta);
    accion('plegar', ruta);
  } else {
    desplegadas.add(ruta);
    accion('listar', ruta);
  }
  dibujarArbol();
}

const LENGUAJES = {
  py: 'python', js: 'javascript', mjs: 'javascript', cjs: 'javascript', jsx: 'javascript', ts: 'typescript',
  tsx: 'typescript', json: 'json', html: 'xml', htm: 'xml', xml: 'xml', svg: 'xml', css: 'css', scss: 'scss',
  md: 'markdown', ps1: 'powershell', psm1: 'powershell', bat: 'dos', cmd: 'dos', sh: 'bash', java: 'java',
  c: 'c', h: 'c', cpp: 'cpp', hpp: 'cpp', cs: 'csharp', go: 'go', rs: 'rust', php: 'php', rb: 'ruby',
  kt: 'kotlin', swift: 'swift', lua: 'lua', sql: 'sql', yml: 'yaml', yaml: 'yaml', ini: 'ini', toml: 'ini',
  cfg: 'ini', diff: 'diff',
};
const escapar = (texto) => texto.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]);

// Resalta todo el archivo y lo corta en líneas, cerrando y reabriendo los <span> que cruzan un salto.
function lineasResaltadas(texto, nombre) {
  const lenguaje = LENGUAJES[nombre.split('.').pop().toLowerCase()];
  let html = escapar(texto);
  if (window.hljs && lenguaje && hljs.getLanguage(lenguaje) && texto.length < 300000) {
    try {
      html = hljs.highlight(texto, { language: lenguaje, ignoreIllegals: true }).value;
    } catch {}
  }
  const lineas = [];
  let abiertos = [];
  let actual = '';
  for (const parte of html.split(/(<span[^>]*>|<\/span>|\n)/)) {
    if (parte === '\n') {
      lineas.push(actual + '</span>'.repeat(abiertos.length));
      actual = abiertos.join('');
    } else if (parte.startsWith('<span')) {
      abiertos.push(parte);
      actual += parte;
    } else if (parte === '</span>') {
      abiertos.pop();
      actual += parte;
    } else {
      actual += parte;
    }
  }
  lineas.push(actual + '</span>'.repeat(abiertos.length));
  return lineas;
}

function rutaCorta(ruta) {
  return espacio && ruta.startsWith(`${espacio}\\`) ? ruta.slice(espacio.length + 1) : ruta;
}

function archivoEvento({ ruta, nombre, texto, error, origen, cambios, hora }) {
  const otroArchivo = ruta !== abierto;
  abierto = ruta;
  dibujarArbol();
  $('#editor-ruta').textContent = rutaCorta(ruta);
  $('#editor-ruta').title = ruta;
  const estado = $('#editor-estado');
  estado.dataset.origen = origen;
  estado.textContent = {
    jarvis: cambios.length ? `Jarvis lo editó a las ${hora}` : 'Jarvis lo está leyendo',
    propuesta: 'Cambio propuesto: confirmalo en el chat',
    disco: `Cambió en el disco a las ${hora}`,
  }[origen] || '';

  const vista = $('#codigo');
  if (texto == null) {
    vista.replaceChildren(crear('p', 'editor-vacio', error));
    return;
  }
  const desplazamiento = vista.scrollTop;
  const lineas = crear('ol', 'lineas');
  lineas.dataset.origen = origen;
  lineas.innerHTML = lineasResaltadas(texto, nombre)
    .map((html, i) => `<li><span class="num">${i + 1}</span><code>${html || ' '}</code></li>`)
    .join('');
  let orden = 0;
  for (const [desde, hasta] of cambios) {
    if (desde === hasta) {
      lineas.children[Math.min(desde, lineas.children.length - 1)]?.classList.add('borrado');
      continue;
    }
    for (let i = desde; i < hasta && i < lineas.children.length; i++) {
      lineas.children[i].classList.add('cambio');
      lineas.children[i].style.setProperty('--orden', Math.min(orden++, 30));
    }
  }
  vista.replaceChildren(lineas);
  const deJarvis = origen === 'jarvis' || origen === 'propuesta';
  if (deJarvis && alDia) verVista('archivos'); // para ver cómo trabaja
  if (cambios.length && deJarvis) {
    lineas.children[Math.min(cambios[0][0], lineas.children.length - 1)]?.scrollIntoView({ block: 'center' });
  } else {
    vista.scrollTop = otroArchivo ? 0 : desplazamiento; // si lo cambiaste vos, no te mueve de donde estabas
  }
}

// ---------- Recordatorios y memoria

function cuandoTexto(iso) {
  const fecha = new Date(iso);
  const hora = fecha.toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit', hour12: false });
  const dia = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const dias = Math.round((dia(fecha) - dia(new Date())) / 864e5);
  if (dias === 0) return `Hoy ${hora}`;
  if (dias === 1) return `Mañana ${hora}`;
  return `${fecha.toLocaleDateString('es-AR', { weekday: 'short', day: 'numeric', month: 'short' })} ${hora}`;
}

function llenarLista(destino, vacio, elementos, armar) {
  $(destino).replaceChildren(...elementos.map(armar));
  $(vacio).hidden = elementos.length > 0;
}

function botonQuitar(titulo, alTocar) {
  const boton = crear('button', 'quitar');
  boton.type = 'button';
  boton.title = titulo;
  boton.setAttribute('aria-label', titulo);
  boton.innerHTML = icono('cerrar');
  boton.addEventListener('click', alTocar);
  return boton;
}

function recordatorios({ lista: elementos }) {
  llenarLista('#recordatorios', '#recordatorios-vacio', elementos, (r) => {
    const li = crear('li');
    const texto = crear('span');
    texto.append(crear('span', 'cuando', cuandoTexto(r.cuando)), r.mensaje);
    li.append(texto, botonQuitar('Cancelar recordatorio', () => accion('cancelar_recordatorio', r.id)));
    return li;
  });
}

function memoria({ hechos }) {
  llenarLista('#memoria', '#memoria-vacio', hechos, (hecho) => {
    const li = crear('li');
    li.append(crear('span', '', hecho.texto), botonQuitar('Que lo olvide', () => accion('olvidar', hecho.id)));
    return li;
  });
}

// ---------- Tu micrófono

let nivelVos = 0;
let objetivoVos = 0;
let silencioVos;

function mic({ nivel }) {
  objetivoVos = Math.min(1, Math.sqrt(nivel / 0.08));
  const hablando = info.mic && nivel > (info.umbral || 0.01);
  app.classList.toggle('hablando-vos', hablando);
  clearTimeout(silencioVos);
  silencioVos = setTimeout(() => {
    objetivoVos = 0;
    app.classList.remove('hablando-vos');
  }, 400);
  $('#medidor').style.width = `${Math.round(objetivoVos * 100)}%`;
}

// ---------- Compartir pantalla

let flujo = null;
let temporizador = null;
const lienzoCaptura = document.createElement('canvas');
const videoCaptura = document.createElement('video');
videoCaptura.muted = true;

async function compartir() {
  if (flujo) return dejarDeCompartir();
  if (!info.vision) {
    mensaje({ quien: 'error', texto: `Para ver tu pantalla necesito un modelo con visión. Bajalo con «ollama pull ${info.modelo_vision || 'qwen3.5:9b'}» y reiniciame.` });
    return;
  }
  try {
    flujo = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: { max: 10 } }, audio: false });
  } catch {
    return; // cerraste el selector sin elegir nada
  }
  video.srcObject = flujo;
  // Las capturas salen de otro video, fuera de la página: el de la llamada no se dibuja si estás en Archivos.
  videoCaptura.srcObject = flujo;
  videoCaptura.play().catch(() => {});
  flujo.getVideoTracks()[0].addEventListener('ended', dejarDeCompartir); // "Dejar de compartir" del navegador
  videoCaptura.addEventListener('loadeddata', enviarCaptura, { once: true });
  temporizador = setInterval(enviarCaptura, 2000);
  app.classList.add('compartiendo');
  marcarCompartir(true);
  accion('compartir', true);
}

function marcarCompartir(activo) {
  $$('[data-accion="pantalla"]').forEach((b) => {
    b.setAttribute('aria-pressed', String(activo));
    b.title = activo ? 'Dejar de compartir' : 'Compartir pantalla';
  });
}

function dejarDeCompartir() {
  if (!flujo) return;
  flujo.getTracks().forEach((pista) => pista.stop());
  flujo = null;
  video.srcObject = videoCaptura.srcObject = null;
  clearInterval(temporizador);
  app.classList.remove('compartiendo');
  marcarCompartir(false);
  accion('compartir', false);
}

async function enviarCaptura() {
  if (!flujo || !videoCaptura.videoWidth) return;
  const escala = Math.min(1, 1280 / videoCaptura.videoWidth); // más grande no mejora la respuesta y la hace más lenta
  lienzoCaptura.width = Math.round(videoCaptura.videoWidth * escala);
  lienzoCaptura.height = Math.round(videoCaptura.videoHeight * escala);
  lienzoCaptura.getContext('2d').drawImage(videoCaptura, 0, 0, lienzoCaptura.width, lienzoCaptura.height);
  const imagen = await new Promise((listo) => lienzoCaptura.toBlob(listo, 'image/jpeg', 0.8));
  if (imagen) {
    await fetch('/pantalla', { method: 'POST', headers: { 'X-Jarvis': token, 'Content-Type': 'image/jpeg' }, body: imagen }).catch(() => {});
  }
}

// ---------- El reactor: la cara de Jarvis

const lienzo = $('#reactor');
const ctx = lienzo.getContext('2d');
const movimientoReducido = matchMedia('(prefers-reduced-motion: reduce)');
const TAU = Math.PI * 2;
const COLORES = { holo: [90, 212, 255], oro: [242, 184, 75], rojo: [255, 75, 92] };
const VELOCIDAD = { pensando: 2.6, transcribiendo: 1.3, iniciando: 1, hablando: 0.5 };
const reactor = { giro: 0, contragiro: 0, nivel: 0, arranque: 0, color: [...COLORES.holo] };
let voz = null; // envolvente de la frase que suena: { envolvente, paso, inicio }
let anterior = performance.now();

function nivelDeVoz(ahora) {
  if (!voz) return 0;
  const i = Math.floor((ahora - voz.inicio) / 1000 / voz.paso);
  if (i >= voz.envolvente.length) {
    voz = null;
    return 0;
  }
  return voz.envolvente[Math.max(0, i)];
}

function cuadro(ahora) {
  const dt = Math.min(0.05, (ahora - anterior) / 1000);
  anterior = ahora;
  const estado = app.dataset.estado;
  const quieto = movimientoReducido.matches ? 0 : 1;
  const velocidad = VELOCIDAD[estado] ?? 0.16;
  reactor.giro += dt * velocidad * quieto;
  reactor.contragiro -= dt * velocidad * 0.55 * quieto;
  reactor.arranque = Math.min(1, reactor.arranque + dt / 1.8);
  reactor.nivel += (nivelDeVoz(ahora) - reactor.nivel) * Math.min(1, dt * 20);
  const destino = app.classList.contains('caido') ? COLORES.rojo : estado === 'confirmando' ? COLORES.oro : COLORES.holo;
  reactor.color = reactor.color.map((c, i) => c + (destino[i] - c) * Math.min(1, dt * 4));
  const pulso = quieto ? 0.5 + 0.5 * Math.sin((ahora / 1000) * (estado === 'pensando' ? 5 : 1.3)) : 0.5;
  const brillo = { iniciando: 0.45, inactivo: 0.6 }[estado] ?? (app.classList.contains('caido') ? 0.3 : 0.85);

  nivelVos += (objetivoVos - nivelVos) * Math.min(1, dt * 14);
  $('#mosaico-vos').style.setProperty('--nivel-vos', nivelVos.toFixed(3));

  dibujarReactor(ahora, pulso, brillo);
  requestAnimationFrame(cuadro);
}

function dibujarReactor(ahora, pulso, brillo) {
  const dpr = devicePixelRatio || 1;
  const ancho = lienzo.clientWidth;
  const alto = lienzo.clientHeight;
  if (lienzo.width !== Math.round(ancho * dpr) || lienzo.height !== Math.round(alto * dpr)) {
    lienzo.width = Math.round(ancho * dpr);
    lienzo.height = Math.round(alto * dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, ancho, alto);
  const R = Math.min(ancho, alto) * 0.36;
  if (R < 10) return;
  const [r, g, b] = reactor.color.map(Math.round);
  const color = (a) => `rgba(${r},${g},${b},${a})`;
  const armado = 1 - (1 - reactor.arranque) ** 3; // el arranque dibuja los anillos de a poco
  const nivel = reactor.nivel;

  ctx.save();
  ctx.translate(ancho / 2, alto / 2);

  const halo = ctx.createRadialGradient(0, 0, R * 0.1, 0, 0, R * 1.35);
  halo.addColorStop(0, color(0.14 * brillo + nivel * 0.18));
  halo.addColorStop(1, color(0));
  ctx.fillStyle = halo;
  ctx.fillRect(-R * 1.4, -R * 1.4, R * 2.8, R * 2.8);

  // Ondas de la voz, hacia afuera.
  if (nivel > 0.01) {
    const barras = 120;
    ctx.strokeStyle = color(0.75);
    ctx.lineWidth = Math.max(1.4, R * 0.011);
    ctx.beginPath();
    for (let i = 0; i < barras; i++) {
      const a = (i / barras) * TAU;
      const ruido = 0.45 + 0.55 * Math.abs(Math.sin(i * 1.7 + ahora * 0.008) * Math.sin(i * 0.43 - ahora * 0.003));
      const largo = R * 0.2 * nivel * ruido;
      ctx.moveTo(Math.cos(a) * R * 1.05, Math.sin(a) * R * 1.05);
      ctx.lineTo(Math.cos(a) * (R * 1.05 + largo), Math.sin(a) * (R * 1.05 + largo));
    }
    ctx.stroke();
  }

  // Marcas, como un dial.
  ctx.save();
  ctx.rotate(reactor.giro * 0.12);
  ctx.strokeStyle = color(0.5);
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  const marcas = Math.floor(72 * armado);
  for (let i = 0; i < marcas; i++) {
    const a = (i / 72) * TAU;
    const largo = i % 6 === 0 ? 0.08 : 0.035;
    ctx.moveTo(Math.cos(a) * R, Math.sin(a) * R);
    ctx.lineTo(Math.cos(a) * R * (1 - largo), Math.sin(a) * R * (1 - largo));
  }
  ctx.stroke();
  ctx.restore();

  anillo(R * 0.88, color(0.2), 1, armado);

  // Arcos que giran: lentos en reposo, rápidos al pensar.
  ctx.save();
  ctx.rotate(reactor.giro);
  ctx.strokeStyle = color(0.85);
  ctx.lineWidth = Math.max(2, R * 0.028);
  for (const [desde, hasta] of [[0, 1.05], [1.35, 1.95], [2.3, 3.9], [4.25, 5.55]]) {
    ctx.beginPath();
    ctx.arc(0, 0, R * 0.8, desde, desde + (hasta - desde) * armado);
    ctx.stroke();
  }
  ctx.restore();

  ctx.save();
  ctx.rotate(reactor.contragiro);
  ctx.setLineDash([R * 0.02, R * 0.034]);
  anillo(R * 0.71, color(0.45), 1.5, 1);
  ctx.setLineDash([]);
  ctx.restore();

  // Bobinas alrededor del núcleo.
  const bobinas = 10;
  ctx.save();
  ctx.rotate(reactor.contragiro * 0.25);
  ctx.fillStyle = color(0.16 + 0.22 * brillo * (0.6 + 0.4 * pulso) + 0.45 * nivel);
  ctx.strokeStyle = color(0.8);
  ctx.lineWidth = 1.2;
  for (let i = 0; i < Math.ceil(bobinas * armado); i++) {
    const a = (i / bobinas) * TAU;
    const ancho1 = (TAU / bobinas) * 0.34;
    const ancho2 = (TAU / bobinas) * 0.4;
    ctx.beginPath();
    ctx.arc(0, 0, R * 0.6, a - ancho2, a + ancho2);
    ctx.arc(0, 0, R * 0.43, a + ancho1, a - ancho1, true);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }
  ctx.restore();

  anillo(R * 0.38, color(0.8), 2, armado);

  const radioNucleo = R * (0.27 + 0.06 * nivel + 0.015 * pulso);
  const nucleo = ctx.createRadialGradient(0, 0, 0, 0, 0, radioNucleo);
  nucleo.addColorStop(0, `rgba(255,255,255,${0.35 + 0.65 * brillo})`);
  nucleo.addColorStop(0.35, color(0.85 * brillo));
  nucleo.addColorStop(1, color(0));
  ctx.fillStyle = nucleo;
  ctx.beginPath();
  ctx.arc(0, 0, radioNucleo, 0, TAU);
  ctx.fill();
  ctx.restore();
}

function anillo(radio, estilo, grosor, fraccion) {
  ctx.strokeStyle = estilo;
  ctx.lineWidth = grosor;
  ctx.beginPath();
  ctx.arc(0, 0, radio, -Math.PI / 2, -Math.PI / 2 + TAU * fraccion);
  ctx.stroke();
}

// ---------- Eventos de Python

const MANEJADORES = {
  inicio: reiniciarChat,
  info: aplicarInfo,
  estado: ponerEstado,
  mensaje,
  herramienta,
  confirmar: pedirConfirmacion,
  confirmado,
  recordatorios,
  memoria,
  mic,
  voz: ({ envolvente, paso }) => (voz = { envolvente, paso, inicio: performance.now() }),
  resultado,
  espacio: espacioEvento,
  carpeta: carpetaEvento,
  archivo: archivoEvento,
  al_dia: () => (alDia = true),
  cerrar: () => window.close(),
};

// ---------- Botones y teclado

$$('[data-icono]').forEach((el) => (el.innerHTML = icono(el.dataset.icono)));
$$('[data-accion="mic"]').forEach((b) => b.addEventListener('click', () => accion('mic', !info.mic)));
$$('[data-accion="sordo"]').forEach((b) => b.addEventListener('click', () => accion('sordo', !info.sordo)));
function unirse() {
  prepararAudio();
  accion('llamada', true);
}
$('#btn-unirse').addEventListener('click', unirse);
$('#canal-llamada').addEventListener('click', () => {
  verVista('llamada');
  if (!info.en_llamada) unirse(); // como en Discord: tocar el canal de voz te mete en la llamada
});
$('#conexion-volver').addEventListener('click', () => verVista('llamada'));
$('#canal-archivos').addEventListener('click', () => verVista('archivos'));
$$('[data-accion="colgar"]').forEach((b) => b.addEventListener('click', () => {
  prepararAudio();
  dejarDeCompartir();
  accion('llamada', false);
}));
$$('[data-accion="pantalla"]').forEach((b) => b.addEventListener('click', compartir));
$('#btn-carpeta').addEventListener('click', () => accion('elegir_carpeta'));
$('#btn-vscode').addEventListener('click', () => accion('vscode'));
$('#btn-chat').addEventListener('click', () => app.classList.toggle('sin-chat'));
$('#canal-chat').addEventListener('click', () => {
  app.classList.remove('sin-chat');
  entrada.focus();
});
$('#btn-nuevo').addEventListener('click', () => accion('nuevo'));
$('#btn-ajustes').addEventListener('click', () => $('#ajustes').showModal());
$('#sel-microfono').addEventListener('change', (e) => accion('microfono', e.target.value));

function ajustarAltura() {
  entrada.style.height = 'auto';
  entrada.style.height = `${Math.min(entrada.scrollHeight, 160)}px`;
}
entrada.addEventListener('input', ajustarAltura);
entrada.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $('#redactar').requestSubmit();
  }
});
$('#redactar').addEventListener('submit', async (e) => {
  e.preventDefault();
  const texto = entrada.value.trim();
  if (!texto) return;
  entrada.value = '';
  ajustarAltura();
  if (flujo) await enviarCaptura(); // que Jarvis vea la pantalla de este momento
  post('/enviar', { texto });
});

document.addEventListener('keydown', (e) => {
  if (e.ctrlKey && e.shiftKey && e.code === 'KeyM') {
    e.preventDefault();
    accion('mic', !info.mic);
  } else if (e.ctrlKey && e.shiftKey && e.code === 'KeyD') {
    e.preventDefault();
    accion('sordo', !info.sordo);
  } else if (e.key.length === 1 && !e.ctrlKey && !e.altKey && !e.metaKey && !e.target.closest('textarea, select, dialog')) {
    app.classList.remove('sin-chat');
    entrada.focus(); // como en Discord: empezás a escribir y va al chat
  }
});

if (innerWidth < 1180) app.classList.add('sin-chat');
verVista('llamada');
conectar();
requestAnimationFrame(cuadro);
