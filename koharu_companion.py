
import csv, math, shutil, threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageStat, ImageTk

def detect_ext(path):
    try: sig = path.read_bytes()[:16]
    except Exception: return None
    if sig.startswith(b"\x89PNG\r\n\x1a\n"): return ".png"
    if sig.startswith(b"\xff\xd8\xff"): return ".jpg"
    if sig.startswith(b"GIF87a") or sig.startswith(b"GIF89a"): return ".gif"
    if sig.startswith(b"BM"): return ".bmp"
    if sig[:4] == b"RIFF" and sig[8:12] == b"WEBP": return ".webp"
    return None

def image_info(path):
    try:
        with Image.open(path) as im:
            return im.width, im.height, im.mode, im.getbands()
    except Exception:
        return None

def image_stats(path):
    try:
        with Image.open(path) as im:
            small = im.resize((128,128))
            gray = small.convert("L")
            comp = float(ImageStat.Stat(gray).stddev[0])
            alpha_cov = 1.0
            if "A" in im.getbands():
                a = small.getchannel("A")
                vals = list(a.getdata())
                alpha_cov = sum(1 for v in vals if v > 10) / len(vals)
            return comp, alpha_cov
    except Exception:
        return 0.0, 0.0

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Koharu Companion v0.5")
        self.geometry("1200x800")
        self.minsize(980,650)
        self.resizable(True,True)

        self.project=tk.StringVar(); self.output=tk.StringVar(); self.prefix=tk.StringVar()
        self.minw=tk.IntVar(value=500); self.minh=tk.IntVar(value=500)
        self.png=tk.BooleanVar(value=True); self.sub=tk.BooleanVar(value=True)
        self.target_pages=tk.IntVar(value=79)
        self.full_page_only=tk.BooleanVar(value=True)
        self.min_alpha=tk.DoubleVar(value=0.85)
        self.sortmode=tk.StringVar(value="mtime_asc")
        self.qa=tk.BooleanVar(value=False)

        self.selected=[]      # list of candidate dicts
        self.rows=[]          # row state: export bool + page_no + candidate
        self.preview_imgs=[]
        self.running=False

        self.build()

    def build(self):
        self.columnconfigure(0,weight=1); self.rowconfigure(1,weight=1)
        head=ttk.Frame(self); head.grid(row=0,column=0,sticky="ew",padx=12,pady=8)
        ttk.Label(head,text="Koharu Companion v0.5",font=("Segoe UI",18,"bold")).grid(row=0,column=0,sticky="w")
        ttk.Label(head,text="Scan → confirm thumbnails → edit page numbers / remove wrong pages → export.").grid(row=1,column=0,sticky="w")

        nb=ttk.Notebook(self); nb.grid(row=1,column=0,sticky="nsew",padx=12,pady=8)
        self.tab_export=ttk.Frame(nb); self.tab_confirm=ttk.Frame(nb); self.tab_log=ttk.Frame(nb)
        nb.add(self.tab_export,text="Scan Settings")
        nb.add(self.tab_confirm,text="Confirm / Edit Pages")
        nb.add(self.tab_log,text="Log")
        self.build_export(self.tab_export)
        self.build_confirm(self.tab_confirm)
        self.build_log(self.tab_log)

    def build_export(self,f):
        f.columnconfigure(1,weight=1); pad={"padx":10,"pady":4}
        ttk.Label(f,text="Project / blobs folder").grid(row=0,column=0,sticky="w",**pad)
        ttk.Entry(f,textvariable=self.project).grid(row=0,column=1,sticky="ew",**pad)
        ttk.Button(f,text="Browse",command=self.pick_project).grid(row=0,column=2,**pad)

        ttk.Label(f,text="Output folder").grid(row=1,column=0,sticky="w",**pad)
        ttk.Entry(f,textvariable=self.output).grid(row=1,column=1,sticky="ew",**pad)
        ttk.Button(f,text="Browse",command=self.pick_output).grid(row=1,column=2,**pad)

        ttk.Label(f,text="Filename prefix").grid(row=2,column=0,sticky="w",**pad)
        ttk.Entry(f,textvariable=self.prefix,width=18).grid(row=2,column=1,sticky="w",**pad)

        ttk.Label(f,text="Target page count").grid(row=3,column=0,sticky="w",**pad)
        ttk.Entry(f,textvariable=self.target_pages,width=12).grid(row=3,column=1,sticky="w",**pad)

        ttk.Label(f,text="Minimum width").grid(row=4,column=0,sticky="w",**pad)
        ttk.Entry(f,textvariable=self.minw,width=12).grid(row=4,column=1,sticky="w",**pad)

        ttk.Label(f,text="Minimum height").grid(row=5,column=0,sticky="w",**pad)
        ttk.Entry(f,textvariable=self.minh,width=12).grid(row=5,column=1,sticky="w",**pad)

        ttk.Checkbutton(f,text="Scan subfolders",variable=self.sub).grid(row=6,column=0,columnspan=2,sticky="w",**pad)
        ttk.Checkbutton(f,text="Convert everything to PNG",variable=self.png).grid(row=7,column=0,columnspan=2,sticky="w",**pad)

        ttk.Separator(f).grid(row=8,column=0,columnspan=3,sticky="ew",padx=10,pady=6)

        ttk.Checkbutton(f,text="Full-page only: skip text-only transparent layers",variable=self.full_page_only).grid(row=9,column=0,columnspan=2,sticky="w",**pad)
        ttk.Label(f,text="Minimum alpha coverage").grid(row=10,column=0,sticky="w",**pad)
        ttk.Entry(f,textvariable=self.min_alpha,width=12).grid(row=10,column=1,sticky="w",**pad)

        ttk.Label(f,text="Sort mode").grid(row=11,column=0,sticky="w",**pad)
        ttk.Combobox(f,textvariable=self.sortmode,values=["mtime_asc","mtime_desc","filename_asc","filename_desc","size_desc","resolution_desc"],width=20,state="readonly").grid(row=11,column=1,sticky="w",**pad)

        ttk.Checkbutton(f,text="QA split folders (optional)",variable=self.qa).grid(row=12,column=0,columnspan=2,sticky="w",**pad)

        b=ttk.Frame(f); b.grid(row=13,column=0,columnspan=3,sticky="ew",padx=10,pady=8)
        ttk.Button(b,text="Scan + Build Confirm List",command=self.scan_only).grid(row=0,column=0,padx=5)
        ttk.Button(b,text="Collect / Export Checked Pages",command=self.start).grid(row=0,column=1,padx=5)
        ttk.Button(b,text="Stop",command=self.stop).grid(row=0,column=2,padx=5)

        self.progress=ttk.Progressbar(f,mode="determinate")
        self.progress.grid(row=14,column=0,columnspan=3,sticky="ew",padx=10,pady=8)
        self.status=ttk.Label(f,text="Ready")
        self.status.grid(row=15,column=0,columnspan=3,sticky="nw",padx=10,pady=6)

        ttk.Label(
            f,
            text="v0.5: หลัง Scan ให้ไปแท็บ Confirm / Edit Pages เพื่อติ๊กเลือก, แก้เลขหน้า, Move Up/Down, Remove แล้วค่อย Export.\n"
                 "QA split folder จะเอาไฟล์ที่ดูเหมือน blank/flat แยกไปอีกโฟลเดอร์; ถ้าไม่อยากแยก ให้ปิดไว้.",
            foreground="#555"
        ).grid(row=16,column=0,columnspan=3,sticky="sw",padx=10,pady=10)

    def build_confirm(self,f):
        f.rowconfigure(1,weight=1); f.columnconfigure(0,weight=1)
        toolbar=ttk.Frame(f); toolbar.grid(row=0,column=0,sticky="ew",padx=8,pady=6)
        ttk.Button(toolbar,text="Refresh Preview",command=self.refresh_confirm).grid(row=0,column=0,padx=4)
        ttk.Button(toolbar,text="Move Up",command=lambda:self.move_selected(-1)).grid(row=0,column=1,padx=4)
        ttk.Button(toolbar,text="Move Down",command=lambda:self.move_selected(1)).grid(row=0,column=2,padx=4)
        ttk.Button(toolbar,text="Reverse",command=self.reverse_order).grid(row=0,column=3,padx=4)
        ttk.Button(toolbar,text="Remove / Untick",command=self.untick_selected).grid(row=0,column=4,padx=4)
        ttk.Button(toolbar,text="Renumber 001..",command=self.renumber).grid(row=0,column=5,padx=4)
        ttk.Button(toolbar,text="Check Duplicates",command=self.check_duplicates).grid(row=0,column=6,padx=4)

        container=ttk.Frame(f); container.grid(row=1,column=0,sticky="nsew")
        container.rowconfigure(0,weight=1); container.columnconfigure(0,weight=1)

        cols=("export","page","size","alpha","source")
        self.tree=ttk.Treeview(container,columns=cols,show="tree headings",height=18)
        self.tree.heading("#0", text="Thumbnail")
        self.tree.heading("export", text="Export")
        self.tree.heading("page", text="Page No")
        self.tree.heading("size", text="Size")
        self.tree.heading("alpha", text="Alpha")
        self.tree.heading("source", text="Source")
        self.tree.column("#0", width=150, stretch=False)
        self.tree.column("export", width=70, stretch=False)
        self.tree.column("page", width=90, stretch=False)
        self.tree.column("size", width=110, stretch=False)
        self.tree.column("alpha", width=80, stretch=False)
        self.tree.column("source", width=650, stretch=True)
        self.tree.grid(row=0,column=0,sticky="nsew")

        y=ttk.Scrollbar(container,orient="vertical",command=self.tree.yview)
        y.grid(row=0,column=1,sticky="ns")
        self.tree.configure(yscrollcommand=y.set)

        self.tree.bind("<Double-1>", self.on_tree_double_click)

        editor=ttk.Frame(f); editor.grid(row=2,column=0,sticky="ew",padx=8,pady=6)
        ttk.Label(editor,text="Selected Page No:").grid(row=0,column=0,padx=4)
        self.page_edit=tk.StringVar()
        ttk.Entry(editor,textvariable=self.page_edit,width=10).grid(row=0,column=1,padx=4)
        ttk.Button(editor,text="Apply Page No",command=self.apply_page_no).grid(row=0,column=2,padx=4)
        ttk.Label(editor,text="Tip: double-click row to toggle Export ✓/✗").grid(row=0,column=3,padx=12)

    def build_log(self,f):
        f.rowconfigure(0,weight=1); f.columnconfigure(0,weight=1)
        self.log=tk.Text(f,wrap="word"); self.log.grid(row=0,column=0,sticky="nsew")
        sb=ttk.Scrollbar(f,command=self.log.yview); sb.grid(row=0,column=1,sticky="ns")
        self.log.configure(yscrollcommand=sb.set)

    def logmsg(self,s):
        self.log.insert("end",s+"\n"); self.log.see("end"); self.update_idletasks()
    def pick_project(self):
        d=filedialog.askdirectory(title="Select Koharu project or blobs folder")
        if d: self.project.set(d)
    def pick_output(self):
        d=filedialog.askdirectory(title="Select output folder")
        if d: self.output.set(d)
    def scan_root(self):
        p=Path(self.project.get().strip()); return p/"blobs" if (p/"blobs").exists() else p

    def candidates(self):
        src=Path(self.project.get().strip())
        if not src.exists(): raise FileNotFoundError("Project/blobs folder does not exist")
        files=[p for p in self.scan_root().glob("**/*" if self.sub.get() else "*") if p.is_file()]
        out=[]
        minw=int(self.minw.get()); minh=int(self.minh.get()); min_alpha=float(self.min_alpha.get())
        for p in files:
            ext=detect_ext(p)
            if not ext: continue
            info=image_info(p)
            if not info: continue
            w,h,mode,bands=info
            if w<minw or h<minh: continue
            comp,alpha=image_stats(p)
            if self.full_page_only.get() and alpha < min_alpha:
                continue
            size=p.stat().st_size; mt=p.stat().st_mtime
            score=math.log(max(size,1))*10 + comp*2 + alpha*100 + (mt/1e9)
            out.append({"path":p,"ext":ext,"w":w,"h":h,"mode":mode,"bands":"".join(bands),"size":size,"mtime":mt,"complexity":comp,"alpha":alpha,"score":score})
        return self.sort_candidates(out)

    def sort_candidates(self,cs):
        mode=self.sortmode.get()
        if mode=="mtime_asc": return sorted(cs,key=lambda x:(x["mtime"],str(x["path"])))
        if mode=="mtime_desc": return sorted(cs,key=lambda x:(x["mtime"],str(x["path"])), reverse=True)
        if mode=="filename_asc": return sorted(cs,key=lambda x:str(x["path"]))
        if mode=="filename_desc": return sorted(cs,key=lambda x:str(x["path"]), reverse=True)
        if mode=="size_desc": return sorted(cs,key=lambda x:x["size"], reverse=True)
        if mode=="resolution_desc": return sorted(cs,key=lambda x:(x["w"]*x["h"],x["size"]), reverse=True)
        return cs

    def scan_only(self):
        try:
            self.log.delete("1.0","end")
            cs=self.candidates()
            target=max(1,int(self.target_pages.get()))
            self.selected=cs[:target]
            self.rows=[]
            for i,c in enumerate(self.selected,1):
                self.rows.append({"export":True,"page":i,"candidate":c})
            self.status.config(text=f"Scan complete: candidates {len(cs)}, selected {len(self.rows)} / target {target}")
            self.logmsg(f"Scan root: {self.scan_root()}")
            self.logmsg(f"Candidates after filters: {len(cs)}")
            self.logmsg(f"Selected pages: {len(self.rows)}")
            self.refresh_confirm()
            messagebox.showinfo("Scan complete", "ไปที่แท็บ Confirm / Edit Pages เพื่อตรวจ thumbnail และแก้เลขหน้าได้เลย")
        except Exception as e:
            messagebox.showerror("Error",str(e)); self.status.config(text=f"Error: {e}")

    def refresh_confirm(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.preview_imgs=[]
        for idx,row in enumerate(self.rows):
            c=row["candidate"]
            try:
                with Image.open(c["path"]) as im:
                    im.thumbnail((120,160))
                    img=ImageTk.PhotoImage(im.copy())
                    self.preview_imgs.append(img)
            except Exception:
                img=None
            values=("✓" if row["export"] else "✗", f"{int(row['page']):03d}", f"{c['w']}x{c['h']}", f"{c['alpha']:.2f}", str(c["path"]))
            self.tree.insert("", "end", iid=str(idx), text="", image=img, values=values)

    def selected_index(self):
        sel=self.tree.selection()
        if not sel: return None
        return int(sel[0])

    def on_tree_double_click(self,event):
        idx=self.selected_index()
        if idx is None: return
        self.rows[idx]["export"] = not self.rows[idx]["export"]
        self.refresh_confirm()

    def apply_page_no(self):
        idx=self.selected_index()
        if idx is None: return
        try:
            n=int(self.page_edit.get())
        except Exception:
            messagebox.showerror("Error","Page number must be integer")
            return
        self.rows[idx]["page"]=n
        self.refresh_confirm()

    def move_selected(self,delta):
        idx=self.selected_index()
        if idx is None: return
        ni=idx+delta
        if ni<0 or ni>=len(self.rows): return
        self.rows[idx],self.rows[ni]=self.rows[ni],self.rows[idx]
        self.refresh_confirm()
        self.tree.selection_set(str(ni))

    def reverse_order(self):
        self.rows=list(reversed(self.rows))
        self.refresh_confirm()
        self.status.config(text="Order reversed")

    def untick_selected(self):
        idx=self.selected_index()
        if idx is None: return
        self.rows[idx]["export"]=False
        self.refresh_confirm()

    def renumber(self):
        n=1
        for row in self.rows:
            if row["export"]:
                row["page"]=n
                n+=1
        self.refresh_confirm()

    def check_duplicates(self):
        pages=[row["page"] for row in self.rows if row["export"]]
        dup=sorted({p for p in pages if pages.count(p)>1})
        if dup:
            messagebox.showwarning("Duplicate page numbers", "เลขหน้าซ้ำ: " + ", ".join(map(str,dup)))
        else:
            messagebox.showinfo("OK","ไม่มีเลขหน้าซ้ำ")

    def classify(self,c):
        return "Blank_or_No_Text" if c["complexity"] < 8 else "OK"

    def start(self):
        if self.running: return
        if not self.project.get().strip() or not self.output.get().strip():
            messagebox.showerror("Error","Please select source and output folders"); return
        if not self.rows:
            messagebox.showerror("Error","กรุณากด Scan ก่อน แล้วตรวจใน Confirm / Edit Pages")
            return
        pages=[row["page"] for row in self.rows if row["export"]]
        dup=sorted({p for p in pages if pages.count(p)>1})
        if dup:
            if not messagebox.askyesno("Duplicate page numbers", "มีเลขหน้าซ้ำ: "+", ".join(map(str,dup))+"\nExport ต่อไหม?"):
                return
        Path(self.output.get().strip()).mkdir(parents=True,exist_ok=True)
        self.running=True; self.log.delete("1.0","end")
        threading.Thread(target=self.worker,daemon=True).start()

    def stop(self):
        self.running=False; self.status.config(text="Stopping...")

    def worker(self):
        try:
            rows=[r for r in self.rows if r["export"]]
            out=Path(self.output.get().strip())
            pref=self.prefix.get().strip()+"_" if self.prefix.get().strip() else ""
            self.progress["maximum"]=max(len(rows),1); self.progress["value"]=0
            report=[]; count=0
            for i,row in enumerate(rows,1):
                if not self.running: break
                self.progress["value"]=i
                c=row["candidate"]
                status=self.classify(c) if self.qa.get() else "All"
                od=out/status if self.qa.get() else out
                od.mkdir(parents=True,exist_ok=True)
                ext=".png" if self.png.get() else c["ext"]
                dest=od/f"{pref}{int(row['page']):03d}{ext}"
                try:
                    if self.png.get():
                        with Image.open(c["path"]) as im:
                            if im.mode not in ("RGB","RGBA"): im=im.convert("RGBA")
                            im.save(dest)
                    else:
                        shutil.copy2(c["path"],dest)
                except Exception as e:
                    self.logmsg(f"SKIP failed: {c['path']} -> {e}"); continue
                count+=1
                report.append({"page":row["page"],"status":status,"output":str(dest),"source":str(c["path"]),"width":c["w"],"height":c["h"],"alpha":round(c["alpha"],3),"size":c["size"],"complexity":round(c["complexity"],2)})
                self.status.config(text=f"Copied {count}/{len(rows)}")
                self.logmsg(f"{dest.name} [{status}] <= {c['path'].name}")
            rp=out/"report.csv"
            with rp.open("w",newline="",encoding="utf-8-sig") as f:
                wr=csv.DictWriter(f,fieldnames=["page","status","output","source","width","height","alpha","size","complexity"])
                wr.writeheader(); wr.writerows(report)
            self.running=False
            self.status.config(text=f"Done: copied {count}. Report: {rp}")
            messagebox.showinfo("Done",f"Copied {count} images.\nOutput:\n{out}\nReport:\n{rp}")
        except Exception as e:
            self.running=False; self.status.config(text=f"Error: {e}"); messagebox.showerror("Error",str(e))

if __name__=="__main__":
    App().mainloop()
