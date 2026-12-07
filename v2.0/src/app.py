import os
import json
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk, scrolledtext
import configparser
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from openai import OpenAI

_CONFIG_INI = "settings.ini"
_CACHE_FILE = "translation_cache.json"

class TranslationGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("AI Translate RenPy TURBO v2.0")
        self.root.resizable(False, False)
        
        self.api_key_var = tk.StringVar()
        self.api_url_var = tk.StringVar(value="https://openrouter.ai")
        self.translate_to_var = tk.StringVar(value="Russian")
        self.input_path_var = tk.StringVar()
        self.output_path_var = tk.StringVar()
        self.engine_var = tk.StringVar(value="google/gemini-2.5-flash-lite")
        self.batch_size_var = tk.StringVar(value="80")
        self.threads_var = tk.StringVar(value="12")
        self.temperature_var = tk.StringVar(value="0.2")
        self.prompt_var = tk.StringVar(
            value="Professional Ren'Py translator. Translate text into Russian naturally with proper cases and gender. Preserve all tags like [] and {}. Output format strictly as 'NUMBER: TRANSLATION' for each item. No quotes, no markdown, no explanations."
        )
        self.theme_var = tk.StringVar(value="dark")
        
        self.is_running = False
        self.saved_glossary = ""
        self.cache = self.load_cache()
        self.cache_lock = threading.Lock()
        
        self.load_config()
        self.apply_theme()
        self.create_widgets()

    def load_cache(self):
        if os.path.exists(_CACHE_FILE):
            try:
                with open(_CACHE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def save_cache(self):
        with self.cache_lock:
            with open(_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=2)
    def apply_theme(self):
        style = ttk.Style()
        style.theme_use('clam')
        if self.theme_var.get().lower() == "dark":
            bg, fg, entry_bg = "#2b2b2b", "#ffffff", "#3c3f41"
            self.root.configure(bg=bg)
            for w in ("*Label", "*Frame"):
                self.root.option_add(f"{w}.background", bg)
            self.root.option_add("*Label.foreground", fg)
            for w in ("*Entry", "*Button", "*Text"):
                self.root.option_add(f"{w}.background", entry_bg)
                self.root.option_add(f"{w}.foreground", fg)
            self.root.option_add("*Entry.insertBackground", fg)
            self.root.option_add("*Text.insertBackground", fg)
            style.configure("Horizontal.TProgressbar", troughcolor=entry_bg, background="#2ecc71")
        else:
            style.theme_use('default')

    def create_widgets(self):
        padding = {'padx': 5, 'pady': 5}
        main_container = tk.Frame(self.root)
        main_container.pack(padx=10, pady=10)

        left_panel = tk.Frame(main_container)
        left_panel.grid(row=0, column=0, sticky='n')

        tk.Label(left_panel, text="API Key:").grid(row=0, column=0, sticky='e', **padding)
        tk.Entry(left_panel, textvariable=self.api_key_var, width=45, show="*").grid(row=0, column=1, sticky='w', **padding)
        
        tk.Label(left_panel, text="API URL:").grid(row=1, column=0, sticky='e', **padding)
        tk.Entry(left_panel, textvariable=self.api_url_var, width=45).grid(row=1, column=1, sticky='w', **padding)

        tk.Label(left_panel, text="Target Lang:").grid(row=2, column=0, sticky='e', **padding)
        tk.Entry(left_panel, textvariable=self.translate_to_var, width=45).grid(row=2, column=1, sticky='w', **padding)

        tk.Label(left_panel, text="Input Path:").grid(row=3, column=0, sticky='e', **padding)
        in_frame = tk.Frame(left_panel)
        in_frame.grid(row=3, column=1, sticky='w')
        tk.Entry(in_frame, textvariable=self.input_path_var, width=35).pack(side=tk.LEFT)
        tk.Button(in_frame, text="...", command=self.browse_input).pack(side=tk.LEFT, padx=2)

        tk.Label(left_panel, text="Output Path:").grid(row=4, column=0, sticky='e', **padding)
        out_frame = tk.Frame(left_panel)
        out_frame.grid(row=4, column=1, sticky='w')
        tk.Entry(out_frame, textvariable=self.output_path_var, width=35).pack(side=tk.LEFT)
        tk.Button(out_frame, text="...", command=self.browse_output).pack(side=tk.LEFT, padx=2)
        tk.Label(left_panel, text="Model Engine:").grid(row=5, column=0, sticky='e', **padding)
        tk.Entry(left_panel, textvariable=self.engine_var, width=45).grid(row=5, column=1, sticky='w', **padding)

        tk.Label(left_panel, text="Batch / Threads / Temp:").grid(row=6, column=0, sticky='e', **padding)
        p_frame = tk.Frame(left_panel)
        p_frame.grid(row=6, column=1, sticky='w')
        tk.Entry(p_frame, textvariable=self.batch_size_var, width=7).pack(side=tk.LEFT)
        tk.Label(p_frame, text=" Thr:").pack(side=tk.LEFT)
        tk.Entry(p_frame, textvariable=self.threads_var, width=5).pack(side=tk.LEFT)
        tk.Label(p_frame, text=" Temp:").pack(side=tk.LEFT)
        tk.Entry(p_frame, textvariable=self.temperature_var, width=6).pack(side=tk.LEFT)

        right_panel = tk.Frame(main_container)
        right_panel.grid(row=0, column=1, rowspan=7, padx=(20, 0), sticky='n')
        
        tk.Label(right_panel, text="Glossary (Name=Translation):", font=('Arial', 9, 'bold')).pack()
        self.glossary_text = scrolledtext.ScrolledText(right_panel, width=35, height=15, font=('Consolas', 9))
        self.glossary_text.pack()
        if self.saved_glossary:
            self.glossary_text.insert(tk.END, self.saved_glossary)

        bottom_panel = tk.Frame(self.root)
        bottom_panel.pack(fill='x', padx=15, pady=(0, 10))

        tk.Label(bottom_panel, text="System Prompt:").pack(anchor='w')
        tk.Entry(bottom_panel, textvariable=self.prompt_var, width=100).pack(fill='x', pady=2)

        btn_row = tk.Frame(bottom_panel)
        btn_row.pack(fill='x', pady=5)
        
        self.start_button = tk.Button(btn_row, text="START TURBO", command=self.start_translation, bg="#2ecc71", fg="white", font=('Arial', 10, 'bold'), width=20)
        self.start_button.pack(side=tk.LEFT, padx=5)
        
        self.stop_button = tk.Button(btn_row, text="STOP", command=self.stop_translation, state=tk.DISABLED, bg="#e74c3c", fg="white", width=15)
        self.stop_button.pack(side=tk.LEFT, padx=5)

        self.progress_bar = ttk.Progressbar(bottom_panel, orient='horizontal', mode='determinate')
        self.progress_bar.pack(fill='x', pady=5)

        self.log_text = tk.Text(bottom_panel, height=10, width=100, font=('Consolas', 9))
        self.log_text.pack()

    def browse_input(self):
        path = filedialog.askdirectory()
        if path: self.input_path_var.set(path)

    def browse_output(self):
        path = filedialog.askdirectory()
        if path: self.output_path_var.set(path)

    def log(self, message):
        self.root.after(0, lambda: (self.log_text.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] {message}\n"), self.log_text.see(tk.END)))
    def save_config(self):
        config = configparser.ConfigParser()
        config['Settings'] = {
            "theme": self.theme_var.get(),
            "api_key": self.api_key_var.get(),
            "api_url": self.api_url_var.get(),
            "engine": self.engine_var.get(),
            "batch_size": self.batch_size_var.get(),
            "threads": self.threads_var.get(),
            "temperature": self.temperature_var.get(),
            "prompt": self.prompt_var.get(),
            "translate_to": self.translate_to_var.get(),
            "input_path": self.input_path_var.get(),
            "output_path": self.output_path_var.get(),
            "glossary": self.glossary_text.get(1.0, tk.END).strip()
        }
        with open(_CONFIG_INI, "w", encoding='utf-8') as f:
            config.write(f)

    def load_config(self):
        config = configparser.ConfigParser()
        if os.path.exists(_CONFIG_INI):
            config.read(_CONFIG_INI, encoding='utf-8')
            if 'Settings' in config:
                s = config['Settings']
                self.theme_var.set(s.get("theme", "dark"))
                self.api_key_var.set(s.get("api_key", ""))
                self.api_url_var.set(s.get("api_url", "https://openrouter.ai"))
                self.engine_var.set(s.get("engine", "google/gemini-2.5-flash-lite"))
                self.batch_size_var.set(s.get("batch_size", "80"))
                self.threads_var.set(s.get("threads", "12"))
                self.temperature_var.set(s.get("temperature", "0.2"))
                self.prompt_var.set(s.get("prompt", self.prompt_var.get()))
                self.translate_to_var.set(s.get("translate_to", "Russian"))
                self.input_path_var.set(s.get("input_path", ""))
                self.output_path_var.set(s.get("output_path", ""))
                self.saved_glossary = s.get("glossary", "")

    def start_translation(self):
        if not self.api_key_var.get():
            messagebox.showwarning("Warning", "Enter API Key!")
            return
        self.save_config()
        self.is_running = True
        self.start_button.config(state=tk.DISABLED)
        self.stop_button.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        threading.Thread(target=self.process_all_parallel, daemon=True).start()

    def stop_translation(self):
        self.is_running = False
        self.log("Stopping process...")
    def process_all_parallel(self):
        t0 = time.time()
        input_dir = self.input_path_var.get()
        output_dir = self.output_path_var.get()
        if not input_dir or not output_dir:
            self.log("Error: Paths not selected!")
            self.reset_ui(); return

        file_records = {}
        unique_texts = set()
        pattern = re.compile(r'^(?P<prefix>\s*(?:old\s+|new\s+|"(?:\\.|[^"\\])*"\s+|[\w\d_]+\s+)?")(?P<text>(?:\\.|[^"\\])+)(?P<suffix>")(?P<extra>.*)$')

        for root, _, filenames in os.walk(input_dir):
            for file in filenames:
                if file.endswith('.rpy'):
                    rel_path = os.path.relpath(os.path.join(root, file), input_dir)
                    with open(os.path.join(input_dir, rel_path), 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                    items = []
                    for i, line in enumerate(lines):
                        match = pattern.match(line)
                        if match and not line.strip().startswith(('#', 'default', 'define')):
                            txt = match.group('text')
                            items.append({'index': i, 'text': txt, 'match': match})
                            if txt not in self.cache:
                                unique_texts.add(txt)
                    file_records[rel_path] = {'lines': lines, 'items': items}

        if not file_records:
            self.log("No .rpy files found!"); self.reset_ui(); return

        texts_to_translate = list(unique_texts)
        total_unique = len(texts_to_translate)
        self.log(f"Files: {len(file_records)} | Unique new strings: {total_unique}")

        if total_unique > 0:
            batch_size = max(1, int(self.batch_size_var.get()))
            max_workers = max(1, int(self.threads_var.get()))
            batches = [texts_to_translate[i:i + batch_size] for i in range(0, total_unique, batch_size)]
            self.root.after(0, lambda: self.progress_bar.configure(maximum=len(batches), value=0))

            url = self.api_url_var.get().strip()
            if "openrouter.ai" in url and not url.endswith("/api/v1"):
                url = f"{url.rstrip('/')}/api/v1"
            elif "127.0.0.1" in url and not url.endswith("/v1"):
                url = f"{url.rstrip('/')}/v1"
            client = OpenAI(api_key=self.api_key_var.get(), base_url=url, timeout=45.0)
            def process_batch(b_idx, batch):
                if not self.is_running:
                    return
                try:
                    translated = self.call_ai(batch, client)
                    with self.cache_lock:
                        for orig, trans in zip(batch, translated):
                            if trans and trans != orig:
                                self.cache[orig] = trans
                except Exception as e:
                    self.log(f"Batch {b_idx} Error: {str(e)}")

            completed = 0
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [executor.submit(process_batch, idx, b) for idx, b in enumerate(batches)]
                for future in as_completed(futures):
                    if not self.is_running:
                        break
                    future.result()
                    completed += 1
                    c_val = completed
                    self.root.after(0, lambda v=c_val: self.progress_bar.configure(value=v))
                    if completed % 5 == 0:
                        self.save_cache()
            self.save_cache()

        for rel_path, data in file_records.items():
            lines = data['lines']
            for it in data['items']:
                new_text = self.cache.get(it['text'], it['text'])
                safe_text = re.sub(r'(?<!\\)"', r'\"', new_text)
                m = it['match']
                lines[it['index']] = f"{m.group('prefix')}{safe_text}{m.group('suffix')}{m.group('extra')}\n"
            out_f = os.path.join(output_dir, rel_path)
            os.makedirs(os.path.dirname(out_f), exist_ok=True)
            with open(out_f, 'w', encoding='utf-8') as f:
                f.writelines(lines)

        self.log(f"DONE in {round(time.time() - t0, 1)}s! All files saved.")
        self.reset_ui()

    def call_ai(self, texts, client):
        glossary = self.glossary_text.get(1.0, tk.END).strip()
        sys_prompt = self.prompt_var.get()
        if glossary:
            sys_prompt += f"\n\nSTRICT GLOSSARY:\n{glossary}"
        user_content = f"TARGET: {self.translate_to_var.get()}\n\nTEXTS:\n" + "\n".join([f"{i}:{t}" for i, t in enumerate(texts)])
        extra_body = {"reasoning": {"effort": "none"}, "provider": {"sort": "throughput"}} if "openrouter.ai" in self.api_url_var.get() else None
        response = client.chat.completions.create(
            model=self.engine_var.get(),
            messages=[{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_content}],
            temperature=float(self.temperature_var.get()),
            max_tokens=8192,
            stream=False,
            extra_body=extra_body
        )
        result_text = response.choices[0].message.content or ""
        results = [None] * len(texts)
        for line in result_text.strip().split('\n'):
            match = re.match(r'^\s*(\d+)\s*[:.)]\s*(.*)$', line)
            if match:
                idx = int(match.group(1))
                content = match.group(2).strip().strip('"').replace('```renpy', '').replace('```', '').strip()
                if 0 <= idx < len(texts):
                    results[idx] = content
        return [res if res is not None else texts[k] for k, res in enumerate(results)]

    def reset_ui(self):
        self.root.after(0, lambda: (
            self.start_button.config(state=tk.NORMAL),
            self.stop_button.config(state=tk.DISABLED),
            setattr(self, 'is_running', False)
        ))

if __name__ == "__main__":
    root = tk.Tk()
    app = TranslationGUI(root)
    root.mainloop()
        