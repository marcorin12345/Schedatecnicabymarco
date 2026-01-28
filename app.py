import streamlit as st
import svgwrite
from PIL import Image
import base64
import io
import json
import os
import re

# --- COSTANTI ---
CONFIG_FILE = "config_auto_save.json"
ICONS_DIR = "icons"
UNIT_REGEX = r"^(.*?)(Kg|kg|cm|mm|L|l|Ø|ml|V|W|Ah|Ah|Hz|h|min|s|bar|psi|g|m|km|V|A|m²|m³)$"

try:
    import cairosvg
    CAIRO_INSTALLED = True
except Exception:
    CAIRO_INSTALLED = False

# --- PERSISTENZA E CARICAMENTO JSON ---
def save_settings_to_local(data):
    try:
        clean_data = {k: v for k, v in data.items() if not k.startswith('f') or k.endswith(('_v','_n'))}
        with open(CONFIG_FILE, "w") as f:
            json.dump(clean_data, f, indent=4)
    except: pass

def load_settings_from_local():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                return json.load(f)
        except: return {}
    return {}

# --- INIZIALIZZAZIONE ---
st.set_page_config(layout="wide", page_title="Schede Grafiche | by Marco Rinaldi")

if 'init' not in st.session_state:
    saved_data = load_settings_from_local()
    for k, v in saved_data.items():
        st.session_state[k] = v
    st.session_state['init'] = True

if not os.path.exists(ICONS_DIR):
    os.makedirs(ICONS_DIR)

# --- CARICAMENTO RISORSE ---
def get_local_svg_b64(icon_name):
    if icon_name == "Seleziona icona": return None
    try:
        path = os.path.join(ICONS_DIR, f"{icon_name}.svg")
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode()
    except: return None

def get_img_b64(uploaded_file):
    if not uploaded_file: return None, None, None
    try:
        img = Image.open(uploaded_file)
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        return base64.b64encode(buffered.getvalue()).decode(), "png", img.size
    except: return None, None, None

# --- FUNZIONI DI DISEGNO ---
def draw_photo_rect(dwg, photo_file, rect, cfg, key):
    b64, fmt, size = get_img_b64(photo_file)
    if b64:
        rx, ry, rw, rh = rect
        ratio = max(rw/size[0], rh/size[1]) * cfg.get(f'{key}_z', 1.0)
        w, h = size[0]*ratio, size[1]*ratio
        px = rx + (rw-w)/2 + cfg.get(f'{key}_x', 0)
        py = ry + (rh-h)/2 + cfg.get(f'{key}_y', 0)
        clip = dwg.defs.add(dwg.clipPath(id=f'clip_{key}'))
        clip.add(dwg.rect(insert=(rx, ry), size=(rw, rh)))
        g = dwg.g(clip_path=f"url(#clip_{key})")
        g.add(dwg.image(href=f"data:image/{fmt};base64,{b64}", insert=(px, py), size=(w, h)))
        dwg.add(g)

def draw_photo_circle(dwg, photo_file, center, r, cfg, key, label=""):
    b64, fmt, size = get_img_b64(photo_file)
    cx, cy = center
    if b64:
        clip = dwg.defs.add(dwg.clipPath(id=f'clip_{key}'))
        clip.add(dwg.circle(center=(cx, cy), r=r))
        ratio = (r*2 / min(size)) * cfg.get(f'{key}_z', 1.0)
        w, h = size[0]*ratio, size[1]*ratio
        ix, iy = cx - w/2 + cfg.get(f'{key}_x', 0), cy - h/2 + cfg.get(f'{key}_y', 0)
        g = dwg.g(clip_path=f"url(#clip_{key})")
        g.add(dwg.image(href=f"data:image/{fmt};base64,{b64}", insert=(ix, iy), size=(w, h)))
        dwg.add(g)
        dwg.add(dwg.circle(center=(cx, cy), r=r, fill="none", stroke=cfg['text_color'], stroke_width=3, stroke_dasharray="10,10"))
    if label:
        l_lines = [l for l in label.split('\n') if l.strip()]
        l_size = 22 * cfg['unit_zoom']
        curr_ly = cy + r + 35
        for line in l_lines:
            dwg.add(dwg.text(line, insert=(cx, curr_ly), text_anchor="middle", font_size=f"{l_size}px", fill=cfg['label_color'], font_family="Arial", font_weight="bold"))
            curr_ly += l_size * cfg['line_spacing']

def draw_spec_circles(dwg, data_slots, points, cfg):
    r_data = 80 * cfg['circle_zoom']
    
    for i, item in enumerate(data_slots):
        if i >= len(points): break
        if not item['val'].strip() and not item['unit'].strip() and item['icon'] == "Seleziona icona": continue
        
        cx, cy = points[i]
        dwg.add(dwg.circle(center=(cx, cy), r=r_data, fill=cfg['circle_color']))
        
        g = dwg.g(transform=f"translate({cx} {cy})")
        v_lines = [l for l in item['val'].split('\n') if l.strip()]
        u_lines = [l for l in item['unit'].split('\n') if l.strip()]
        
        # Parametri specifici per bolla
        ls = item['ls']
        v_size = 40 * item['vz']
        u_size = 18 * item['uz']
        ico_size = 55 * item['iz']
        gap = item['gap']
        
        ico_b64 = get_local_svg_b64(item['icon'])
        has_ico = ico_b64 is not None
        has_txt = len(v_lines) > 0 or len(u_lines) > 0
        
        total_h = 0
        if has_txt: total_h += (len(v_lines) * v_size * ls) + (len(u_lines) * u_size * ls)
        if has_ico: total_h += ico_size + (gap if has_txt else 0)
        
        curr_y = -(total_h / 2) + (ico_size/2 if has_ico and not has_txt else 20)

        if has_ico:
            img_uri = f"data:image/svg+xml;base64,{ico_b64}"
            y_pos = -ico_size/2 if not has_txt else curr_y - 20
            g.add(dwg.image(href=img_uri, insert=(-ico_size/2, y_pos), size=(ico_size, ico_size)))
            curr_y += ico_size + gap

        if has_txt:
            for line in v_lines:
                match = re.match(UNIT_REGEX, line.strip())
                if match:
                    m_t, u_t = match.groups()
                    t_el = dwg.text("", insert=(0, curr_y), text_anchor="middle", font_weight="bold", font_size=f"{v_size}px", fill=cfg['text_color'], font_family="Arial")
                    t_el.add(dwg.tspan(m_t)); t_el.add(dwg.tspan(u_t, font_size=f"{v_size * 0.6}px"))
                    g.add(t_el)
                else:
                    g.add(dwg.text(line, insert=(0, curr_y), text_anchor="middle", font_weight="bold", font_size=f"{v_size}px", fill=cfg['text_color'], font_family="Arial"))
                curr_y += v_size * ls
            for line in u_lines:
                g.add(dwg.text(line, insert=(0, curr_y), text_anchor="middle", font_size=f"{u_size}px", fill=cfg['label_color'], font_family="Arial"))
                curr_y += u_size * ls
        dwg.add(g)

def create_svg(model, data_slots, photos, cfg, extra_labels):
    dwg = svgwrite.Drawing(size=(1080, 1080), debug=False)
    dwg.add(dwg.rect(insert=(0, 0), size=('100%', '100%'), fill='white'))
    spec_points = []
    if model == "A":
        draw_photo_rect(dwg, photos['f1'], (260, 60, 480, 960), cfg, 'f1')
        spec_points = [(120, 140 + i*195) for i in range(4)]
    elif model == "B":
        draw_photo_rect(dwg, photos['f1'], (80, 60, 550, 750), cfg, 'f1')
        spec_points = [(150 + i*210, 930) for i in range(4)]
    elif model == "C":
        draw_photo_rect(dwg, photos['f1'], (80, 260, 550, 750), cfg, 'f1')
        spec_points = [(150 + i*210, 130) for i in range(4)]
    elif model == "D":
        draw_photo_rect(dwg, photos['f1'], (400, 60, 600, 750), cfg, 'f1')
        spec_points = [(150 + i*210, 930) for i in range(4)]
    elif model == "E":
        draw_photo_rect(dwg, photos['f1'], (60, 100, 460, 700), cfg, 'f1')
        draw_photo_rect(dwg, photos['f2'], (560, 100, 460, 700), cfg, 'f2')
        spec_points = [(150 + i*210, 930) for i in range(4)]
    else:
        draw_photo_rect(dwg, photos['f1'], (140, 60, 800, 750), cfg, 'f1')
        spec_points = [(150 + i*210, 930) for i in range(4)]

    if model != "E": draw_photo_circle(dwg, photos['f2'], (cfg['f2_bx'], cfg['f2_by']), cfg['f2_br'], cfg, 'f2', extra_labels[0])
    draw_photo_circle(dwg, photos['f3'], (cfg['f3_bx'], cfg['f3_by']), cfg['f3_br'], cfg, 'f3', extra_labels[1])
    draw_spec_circles(dwg, data_slots, spec_points, cfg)
    return dwg.tostring()

# --- INTERFACCIA ---
available_icons = ["Seleziona icona"] + sorted([f.replace(".svg", "") for f in os.listdir(ICONS_DIR) if f.endswith(".svg")])

with st.sidebar:
    st.header("Nome file")
    fname = st.text_input("Inserisci codice prodotto", value=st.session_state.get('fname', "Progetto"), key="fname")
    if st.button("Salva come Predefinito"):
        curr_state = {k: v for k, v in st.session_state.items() if k not in ['f1', 'f2', 'f3', 'init']}
        save_settings_to_local(curr_state)
        st.success("Impostazioni salvate!")
    if st.button("Reset"): st.session_state.clear(); st.rerun()
    st.divider()
    up_json = st.file_uploader("Importa Progetto JSON", type="json")
    if up_json:
        d = json.load(up_json)
        for k, v in d.items(): st.session_state[k] = v
        st.rerun()

col_in, col_pre = st.columns([1, 1.2], gap="medium")
with col_in:
    mod = st.selectbox("Modello Layout", ["A", "B", "C", "D", "E", "F"], key="model_type")
    with st.expander("Inserisci foto", expanded=True):
        f1, f2, f3 = st.file_uploader("Foto principale", key="f1"), st.file_uploader("Foto 2", key="f2"), st.file_uploader("Foto 3", key="f3")
        lb2, lb3 = st.text_area("Testo foto 2", key="lbl2", height=60), st.text_area("Testo foto 3", key="lbl3", height=60)
        
    with st.expander("Specifiche Tecniche", expanded=True):
        slots = []
        for i in range(1, 5):
            st.markdown(f"**Cerchio {i}**")
            # Prima riga: Contenuti
            c1, c2, c3 = st.columns([1.2, 2, 2])
            ico = c1.selectbox(f"Icona", available_icons, key=f"i{i}", label_visibility="collapsed")
            val = c2.text_area(f"Valore", key=f"v{i}", height=65, label_visibility="collapsed", placeholder="Valore...")
            lab = c3.text_area(f"Testo", key=f"u{i}", height=65, label_visibility="collapsed", placeholder="Etichetta...")
            
            # Seconda riga: Regolazioni fini (compatte)
            r1, r2, r3, r4, r5 = st.columns(5)
            vz_i = r1.number_input("Dimensione Testo 1", 0.1, 3.0, st.session_state.get(f"vz{i}", 1.0), step=0.1, key=f"vz{i}")
            uz_i = r2.number_input("Dimensione Testo 2", 0.1, 3.0, st.session_state.get(f"uz{i}", 1.0), step=0.1, key=f"uz{i}")
            ls_i = r3.number_input("Interlinea Testi", 0.1, 3.0, st.session_state.get(f"ls{i}", 1.1), step=0.1, key=f"ls{i}")
            iz_i = r4.number_input("Dimensione Icona", 0.1, 5.0, st.session_state.get(f"iz{i}", 1.0), step=0.1, key=f"iz{i}")
            ig_i = r5.number_input("Interlinea Icona", 0, 100, st.session_state.get(f"ig{i}", 10), step=1, key=f"ig{i}")
            
            slots.append({"val": val, "unit": lab, "icon": ico, "vz": vz_i, "uz": uz_i, "ls": ls_i, "iz": iz_i, "gap": ig_i})
            if i < 4: st.markdown("---")

    with st.expander("Gestione stile"):
        t_c, l_c, b_c = st.color_picker("Colore Testo 1", "#000000", key="txt_c"), st.color_picker("Colore Testo 2", "#555555", key="lbl_c"), st.color_picker("Colore Cerchio", "#F0F0F0", key="bg_c")
        c_z = st.slider("Dimensione Cerchi", 0.5, 1.5, st.session_state.get("c_z", 1.0), key="c_z")
        u_z_glob = st.session_state.get("u_z", 1.0) # Dummy for back compatibility

with col_pre:
    defs = {"f2bx": 900, "f2by": 220, "f3bx": 900, "f3by": 660}
    if mod == "C": defs.update({"f2by": 480, "f3by": 880})
    if mod == "D": defs.update({"f2bx": 180, "f3bx": 180})
    
    t_tabs = st.tabs(["Layout Foto 1", "Layout Foto 2", "Layout Foto 3"])
    with t_tabs[0]:
        c1, c2, c3 = st.columns(3)
        f1x, f1y, f1z = c1.number_input("X", -0, 1000, key="f1x_v"), c2.number_input("Y", -0, 1000, key="f1y_v"), c3.slider("Zoom", 0.1, 5.0, 1.0, key="f1z_v")
    with t_tabs[1]:
        c1, c2, c3 = st.columns(3)
        f2bx, f2by, f2br = c1.number_input("Box X", 0, 1080, defs["f2bx"], key="f2bx_n"), c2.number_input("Box Y", 0, 1080, defs["f2by"], key="f2by_n"), c3.number_input("Raggio", 10, 500, 150, key="f2br_n")
        c1, c2, c3 = st.columns(3)
        f2x, f2y, f2z = c1.number_input("Foto X", -0, 1000, key="f2x_n"), c2.number_input("Foto Y", -0, 1000, key="f2y_n"), c3.slider("Zoom Foto ", 0.1, 5.0, 1.0, key="f2z_n")
    with t_tabs[2]:
        c1, c2, c3 = st.columns(3)
        f3bx, f3by, f3br = c1.number_input("Box X ", 0, 1080, defs["f3bx"], key="f3bx_n"), c2.number_input("Box Y ", 0, 1080, defs["f3by"], key="f3by_n"), c3.number_input("Raggio ", 10, 500, 150, key="f3br_n")
        c1, c2, c3 = st.columns(3)
        f3x, f3y, f3z = c1.number_input("Foto X ", -0, 1000, key="f3x_n"), c2.number_input("Foto Y ", -0, 1000, key="f3y_n"), c3.slider("Zoom Foto  ", 0.1, 5.0, 1.0, key="f3z_n")

    cfg = {"text_color": t_c, "label_color": l_c, "circle_color": b_c, "circle_zoom": c_z, "line_spacing": 1.1, "unit_zoom": 1.0, "f1_z": f1z, "f1_x": f1x, "f1_y": f1y, "f2_z": f2z, "f2_x": f2x, "f2_y": f2y, "f2_bx": f2bx, "f2_by": f2by, "f2_br": f2br, "f3_z": f3z, "f3_x": f3x, "f3_y": f3y, "f3_bx": f3bx, "f3_by": f3by, "f3_br": f3br}

    try:
        svg_res = create_svg(mod, slots, {'f1':f1, 'f2':f2, 'f3':f3}, cfg, [lb2, lb3])
        st.image(svg_res, use_container_width=True)
        st.divider()
        c1, c2, c3 = st.columns(3)
        c1.download_button(f"💾 SVG", svg_res, f"{fname}.svg", "image/svg+xml")
        curr_st = {k: v for k, v in st.session_state.items() if k not in ['f1', 'f2', 'f3', 'init']}
        c2.download_button(f"📥 JSON", json.dumps(curr_st, indent=4), f"{fname}.json", "application/json")
        if CAIRO_INSTALLED:
            png = cairosvg.svg2png(bytestring=svg_res.encode('utf-8'))
            c3.download_button(f"🖼️ PNG", png, f"{fname}.png", "image/png")
    except Exception as e: st.error(f"Errore: {e}")