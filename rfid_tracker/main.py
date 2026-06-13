import tkinter as tk
from tkinter import messagebox, filedialog
import ttkbootstrap as tb
from ttkbootstrap.constants import *
import threading
import serial
import serial.tools.list_ports
import time
from datetime import datetime
import database
import random
import string
import openpyxl
import os
import sys

def get_resource_path(relative_path):
    """ PyInstaller için dosya yolu bulucu """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

class LoginWindow:
    def __init__(self, top, main_root):
        self.top = top
        self.main_root = main_root
        self.top.title("Sistem Girişi")
        self.top.geometry("400x300")
        
        self.top.update_idletasks()
        x = (self.top.winfo_screenwidth() // 2) - (400 // 2)
        y = (self.top.winfo_screenheight() // 2) - (300 // 2)
        self.top.geometry(f'+{x}+{y}')
        
        frame = tb.Frame(self.top, padding=30)
        frame.pack(fill=BOTH, expand=True)
        
        tb.Label(frame, text="RFID Takip Sistemi", font=("Helvetica", 18, "bold")).pack(pady=(0, 20))
        
        tb.Label(frame, text="Kullanıcı Adı:").pack(anchor=W)
        self.entry_user = tb.Entry(frame, width=30)
        self.entry_user.pack(pady=(0, 10))
        
        tb.Label(frame, text="Şifre:").pack(anchor=W)
        self.entry_pass = tb.Entry(frame, show="*", width=30)
        self.entry_pass.pack(pady=(0, 20))
        self.entry_pass.bind("<Return>", lambda event: self.check_login())
        
        tb.Button(frame, text="Giriş Yap", command=self.check_login, bootstyle=SUCCESS, width=15).pack()
        
        # Giriş penceresi çarpıdan kapatılırsa uygulamayı tamamen kapat
        self.top.protocol("WM_DELETE_WINDOW", self.on_close)

    def on_close(self):
        self.main_root.destroy()

    def check_login(self):
        user = self.entry_user.get()
        pwd = self.entry_pass.get()
        
        if user == "admin" and pwd == "123":
            self.top.destroy()
            self.main_root.deiconify() # Ana pencereyi görünür yap
            app = RFIDApp(self.main_root)
        else:
            messagebox.showerror("Hata", "Kullanıcı adı veya şifre hatalı!", parent=self.top)


class RFIDApp:
    def __init__(self, root):
        self.root = root
        self.root.title("RFID Giriş-Çıkış Takip Sistemi")
        self.root.geometry("900x750")
        
        database.init_db()
        
        self.serial_port = None
        self.is_reading = False
        
        self.create_widgets()
        self.update_clock() # Saati başlat
        
        self.refresh_live_table()
        self.refresh_history_table()
        self.refresh_users_table()
        self.refresh_dashboard()
        
    def create_widgets(self):
        # Üst Panel
        top_frame = tb.Frame(self.root)
        top_frame.pack(fill=X, pady=(0, 10), padx=10)
        
        tb.Label(top_frame, text="Bağlantı Portu:", font=("Helvetica", 10, "bold")).pack(side=LEFT, padx=5, pady=10)
        
        self.port_var = tk.StringVar()
        self.port_combo = tb.Combobox(top_frame, textvariable=self.port_var, state="readonly", width=15)
        self.port_combo.pack(side=LEFT, padx=5, pady=10)
        self.refresh_ports()
        
        tb.Button(top_frame, text="Yenile", command=self.refresh_ports, bootstyle=INFO).pack(side=LEFT, padx=5, pady=10)
        self.btn_connect = tb.Button(top_frame, text="Bağlan", command=self.toggle_connection, bootstyle=SUCCESS)
        self.btn_connect.pack(side=LEFT, padx=10, pady=10)
        
        # SAAT LABELI
        self.lbl_clock = tb.Label(top_frame, text="--:--:--", font=("Helvetica", 14, "bold"), bootstyle=PRIMARY)
        self.lbl_clock.pack(side=RIGHT, padx=10, pady=10)
        
        self.notebook = tb.Notebook(self.root, bootstyle=PRIMARY)
        self.notebook.pack(fill=BOTH, expand=True, padx=10, pady=10)
        
        # --- SEKME 0: ÖZET EKRANI (DASHBOARD) ---
        self.tab_dashboard = tb.Frame(self.notebook, padding=20)
        self.notebook.add(self.tab_dashboard, text=" 📊 Özet Ekranı (Dashboard) ")
        
        self.tab_dashboard.columnconfigure((0,1), weight=1, uniform="a")
        self.tab_dashboard.rowconfigure((0,1), weight=1, uniform="a")
        
        self.lbl_stat_inside = self._create_stat_box(self.tab_dashboard, "Şu An İçerideki Kişi Sayısı", 0, 0, SUCCESS)
        self.lbl_stat_today = self._create_stat_box(self.tab_dashboard, "Bugünkü Toplam Geçiş", 0, 1, INFO)
        self.lbl_stat_total = self._create_stat_box(self.tab_dashboard, "Sistemdeki Kayıtlı Personel", 1, 0, PRIMARY)
        self.lbl_stat_active = self._create_stat_box(self.tab_dashboard, "Günün En Aktif Personeli", 1, 1, WARNING)
        
        # --- SEKME 1: CANLI TAKİP ---
        self.tab_live = tb.Frame(self.notebook)
        self.notebook.add(self.tab_live, text=" Canlı Takip & Kayıt ")
        
        mid_frame = tb.LabelFrame(self.tab_live, text="Yeni Personel Ekle / Kart Okut")
        mid_frame.pack(fill=X, pady=(15, 15), padx=15)
        
        tb.Label(mid_frame, text="Kart UID:").grid(row=0, column=0, padx=5, pady=5, sticky=E)
        self.entry_uid = tb.Entry(mid_frame, width=20)
        self.entry_uid.grid(row=0, column=1, padx=5, pady=5)
        
        tb.Label(mid_frame, text="Ad:").grid(row=0, column=2, padx=5, pady=5, sticky=E)
        self.entry_ad = tb.Entry(mid_frame, width=15)
        self.entry_ad.grid(row=0, column=3, padx=5, pady=5)
        
        tb.Label(mid_frame, text="Soyad:").grid(row=0, column=4, padx=5, pady=5, sticky=E)
        self.entry_soyad = tb.Entry(mid_frame, width=15)
        self.entry_soyad.grid(row=0, column=5, padx=5, pady=5)
        
        tb.Label(mid_frame, text="Departman:").grid(row=1, column=0, padx=5, pady=5, sticky=E)
        self.entry_dep = tb.Entry(mid_frame, width=20)
        self.entry_dep.grid(row=1, column=1, padx=5, pady=5)
        
        tb.Button(mid_frame, text="Personel Kaydet", command=self.save_person, bootstyle=PRIMARY).grid(row=1, column=2, columnspan=2, pady=10, padx=5, sticky=EW)
        
        # Simülasyon Butonları
        sim_frame = tb.Frame(mid_frame)
        sim_frame.grid(row=1, column=4, columnspan=2, pady=10, padx=5, sticky=EW)
        tb.Button(sim_frame, text="Kutudaki Kartı Okut", command=self.simulate_read, bootstyle=WARNING).pack(side=LEFT, padx=(0, 5), fill=X, expand=True)
        tb.Button(sim_frame, text="Rastgele Kart", command=self.simulate_random, bootstyle=SECONDARY).pack(side=LEFT, fill=X, expand=True)
        
        live_table_frame = tb.LabelFrame(self.tab_live, text="Son 20 İşlem")
        live_table_frame.pack(fill=BOTH, expand=True, padx=10, pady=10)
        
        columns = ("ID", "Ad", "Soyad", "İşlem", "Tarih/Saat", "Kart UID")
        self.live_tree = tb.Treeview(live_table_frame, columns=columns, show="headings", bootstyle=PRIMARY)
        for col in columns:
            self.live_tree.heading(col, text=col)
            self.live_tree.column(col, width=120)
        self.live_tree.pack(fill=BOTH, expand=True, padx=10, pady=10)
        
        # --- SEKME 2: KAYIT GEÇMİŞİ ---
        self.tab_history = tb.Frame(self.notebook)
        self.notebook.add(self.tab_history, text=" Kayıt Geçmişi ")
        
        search_frame = tb.Frame(self.tab_history)
        search_frame.pack(fill=X, padx=10, pady=10)
        
        tb.Label(search_frame, text="Arama (Ad, Soyad, UID):").pack(side=LEFT, padx=5)
        self.search_var = tk.StringVar()
        search_entry = tb.Entry(search_frame, textvariable=self.search_var, width=30)
        search_entry.pack(side=LEFT, padx=5)
        search_entry.bind("<Return>", lambda event: self.refresh_history_table())
        
        tb.Button(search_frame, text="Ara", command=self.refresh_history_table, bootstyle=INFO).pack(side=LEFT, padx=5)
        tb.Button(search_frame, text="Tümünü Göster", command=self.clear_search, bootstyle=SECONDARY).pack(side=LEFT, padx=5)
        
        # Silme & Excel Butonları (Ayrı Satıra Alındı)
        action_frame = tb.Frame(self.tab_history)
        action_frame.pack(fill=X, padx=10, pady=(0, 10))
        
        tb.Button(action_frame, text="Tüm Geçmişi Temizle", command=self.delete_all_history, bootstyle=DANGER).pack(side=RIGHT, padx=5)
        tb.Button(action_frame, text="Seçili Kaydı Sil", command=self.delete_selected_record, bootstyle=WARNING).pack(side=RIGHT, padx=5)
        tb.Button(action_frame, text="Excel'e Aktar", command=self.export_to_excel, bootstyle=SUCCESS).pack(side=RIGHT, padx=5)
        
        history_table_frame = tb.Frame(self.tab_history)
        history_table_frame.pack(fill=BOTH, expand=True, padx=10, pady=10)
        
        scrollbar = tb.Scrollbar(history_table_frame, orient=VERTICAL)
        scrollbar.pack(side=RIGHT, fill=Y)
        
        self.history_tree = tb.Treeview(history_table_frame, columns=columns, show="headings", yscrollcommand=scrollbar.set, bootstyle=INFO)
        scrollbar.config(command=self.history_tree.yview)
        for col in columns:
            self.history_tree.heading(col, text=col)
            self.history_tree.column(col, width=120)
        self.history_tree.pack(fill=BOTH, expand=True)

        # --- SEKME 3: KULLANICILAR ---
        self.tab_users = tb.Frame(self.notebook)
        self.notebook.add(self.tab_users, text=" Kullanıcılar ")
        
        users_top_frame = tb.Frame(self.tab_users)
        users_top_frame.pack(fill=X, padx=10, pady=10)
        
        tb.Label(users_top_frame, text="Kayıtlı Personel Listesi", font=("Helvetica", 12, "bold")).pack(side=LEFT, padx=5)
        tb.Button(users_top_frame, text="Seçili Kullanıcıyı Sil", command=self.delete_selected_user, bootstyle=DANGER).pack(side=RIGHT, padx=5)
        tb.Button(users_top_frame, text="Yenile", command=self.refresh_users_table, bootstyle=INFO).pack(side=RIGHT, padx=5)

        users_table_frame = tb.Frame(self.tab_users)
        users_table_frame.pack(fill=BOTH, expand=True, padx=10, pady=10)
        
        users_scrollbar = tb.Scrollbar(users_table_frame, orient=VERTICAL)
        users_scrollbar.pack(side=RIGHT, fill=Y)
        
        user_columns = ("Kart UID", "Ad", "Soyad", "Departman")
        self.users_tree = tb.Treeview(users_table_frame, columns=user_columns, show="headings", yscrollcommand=users_scrollbar.set, bootstyle=PRIMARY)
        users_scrollbar.config(command=self.users_tree.yview)
        
        for col in user_columns:
            self.users_tree.heading(col, text=col)
            self.users_tree.column(col, width=150)
        self.users_tree.pack(fill=BOTH, expand=True)

        # Status Bar
        self.status_var = tk.StringVar()
        self.status_var.set("Sistem Hazır. Bağlantı bekleniyor...")
        tb.Label(self.root, textvariable=self.status_var, relief=SUNKEN, anchor=W).pack(fill=X, side=BOTTOM, padx=5, pady=5)

    def _create_stat_box(self, parent, title, row, col, style):
        lf = tb.LabelFrame(parent, text=title, padx=20, pady=20)
        lf.grid(row=row, column=col, padx=15, pady=15, sticky="nsew")
        val_label = tb.Label(lf, text="-", font=("Helvetica", 28, "bold"), bootstyle=style)
        val_label.pack(expand=True)
        return val_label

    def update_clock(self):
        now = datetime.now().strftime("%d %b %Y - %H:%M:%S")
        self.lbl_clock.config(text=now)
        self.root.after(1000, self.update_clock)

    def refresh_dashboard(self):
        stats = database.istatistikleri_getir()
        self.lbl_stat_inside.config(text=str(stats.get("icerideki_kisi", 0)))
        self.lbl_stat_today.config(text=str(stats.get("bugunku_gecis", 0)))
        self.lbl_stat_total.config(text=str(stats.get("toplam_personel", 0)))
        
        # En aktif personel bazen isimsiz uzun olabilir, font küçülebilir
        en_aktif_text = str(stats.get("en_aktif", "Yok"))
        self.lbl_stat_active.config(text=en_aktif_text, font=("Helvetica", 16, "bold"))

    def refresh_ports(self):
        ports = [port.device for port in serial.tools.list_ports.comports()]
        self.port_combo["values"] = ports
        if ports:
            self.port_combo.current(0)
            
    def toggle_connection(self):
        if self.is_reading:
            self.is_reading = False
            if self.serial_port:
                self.serial_port.close()
            self.btn_connect.config(text="Bağlan", bootstyle=SUCCESS)
            self.status_var.set("Bağlantı kesildi.")
        else:
            port = self.port_var.get()
            if not port:
                messagebox.showerror("Hata", "Lütfen bir port seçin!")
                return
            try:
                self.serial_port = serial.Serial(port, 9600, timeout=1)
                self.is_reading = True
                self.btn_connect.config(text="Kes", bootstyle=DANGER)
                self.status_var.set(f"{port} üzerinden bağlanıldı. Kart bekleniyor...")
                threading.Thread(target=self.read_from_serial, daemon=True).start()
            except Exception as e:
                messagebox.showerror("Hata", f"Bağlantı hatası: {e}")

    def read_from_serial(self):
        while self.is_reading:
            try:
                if self.serial_port and self.serial_port.in_waiting > 0:
                    line = self.serial_port.readline().decode("utf-8").strip()
                    if line.startswith("UID:"):
                        uid = line.replace("UID:", "").strip()
                        self.process_card(uid)
            except Exception as e:
                print(f"Seri port okuma hatası: {e}")
                time.sleep(1)

    def process_card(self, uid):
        self.root.after(0, self._process_card_logic, uid)

    def _process_card_logic(self, uid):
        self.entry_uid.delete(0, tk.END)
        self.entry_uid.insert(0, uid)
        
        person = database.personel_bul(uid)
        
        if person:
            ad, soyad, departman = person
            
            son_islem = database.son_islem_tipini_getir(uid)
            if son_islem == "Giriş":
                islem = "Çıkış"
            else:
                islem = "Giriş"
                
            database.kayit_ekle(uid, islem)
            self.status_var.set(f"{islem} Onaylandı: {ad} {soyad} - {uid}")
            
            # Tüm ekranları güncelle
            self.refresh_live_table()
            self.refresh_history_table()
            self.refresh_dashboard()
        else:
            self.status_var.set(f"Kayıtsız Kart Okutuldu: {uid}")
            
    def simulate_read(self):
        uid = self.entry_uid.get().strip()
        if not uid:
            messagebox.showwarning("Hata", "Lütfen kutuya bir UID girin veya Rastgele seçeneğini kullanın.")
            return
        self.process_card(uid)

    def simulate_random(self):
        # 8 haneli rastgele hex string oluştur
        chars = string.ascii_uppercase[:6] + string.digits
        uid = ''.join(random.choice(chars) for _ in range(8))
        self.process_card(uid)

    def export_to_excel(self):
        records = database.tum_kayitlari_getir("")
        if not records:
            messagebox.showinfo("Bilgi", "Dışa aktarılacak kayıt bulunamadı.")
            return
            
        file_path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel Files", "*.xlsx"), ("All Files", "*.*")],
            title="Excel Olarak Kaydet",
            initialfile="Gecis_Kayitlari.xlsx"
        )
        
        if file_path:
            try:
                wb = openpyxl.Workbook()
                ws = wb.active
                ws.title = "Kayıtlar"
                
                # Başlıkları yaz
                headers = ["ID", "Ad", "Soyad", "İşlem", "Tarih/Saat", "Kart UID"]
                ws.append(headers)
                
                # Verileri yaz
                for row in records:
                    ad = row[1] if row[1] else "Kayıtsız"
                    soyad = row[2] if row[2] else ""
                    ws.append([row[0], ad, soyad, row[3], row[4], row[5]])
                
                # Sütun genişliklerini ayarla
                for col in ws.columns:
                    max_length = 0
                    column = col[0].column_letter
                    for cell in col:
                        try:
                            if len(str(cell.value)) > max_length:
                                max_length = len(str(cell.value))
                        except:
                            pass
                    adjusted_width = (max_length + 2)
                    ws.column_dimensions[column].width = adjusted_width
                    
                wb.save(file_path)
                messagebox.showinfo("Başarılı", "Kayıtlar Excel dosyasına başarıyla aktarıldı!")
            except Exception as e:
                messagebox.showerror("Hata", f"Excel oluşturulurken bir hata oluştu:\n{e}")

    def save_person(self):
        uid = self.entry_uid.get().strip()
        ad = self.entry_ad.get().strip()
        soyad = self.entry_soyad.get().strip()
        dep = self.entry_dep.get().strip()
        
        if not all([uid, ad, soyad]):
            messagebox.showwarning("Eksik Bilgi", "Lütfen UID, Ad ve Soyad alanlarını doldurun!")
            return
            
        success, msg = database.personel_ekle(uid, ad, soyad, dep)
        if success:
            messagebox.showinfo("Başarılı", msg)
            self.entry_ad.delete(0, tk.END)
            self.entry_soyad.delete(0, tk.END)
            self.entry_dep.delete(0, tk.END)
            self.refresh_users_table()
            self.refresh_dashboard()
        else:
            messagebox.showerror("Hata", msg)

    def refresh_live_table(self):
        for item in self.live_tree.get_children():
            self.live_tree.delete(item)
            
        records = database.son_kayitlari_getir(20)
        for row in records:
            ad = row[1] if row[1] else "Kayıtsız"
            soyad = row[2] if row[2] else ""
            self.live_tree.insert("", tk.END, values=(row[0], ad, soyad, row[3], row[4], row[5]))

    def clear_search(self):
        self.search_var.set("")
        self.refresh_history_table()

    def refresh_history_table(self):
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)
            
        search_term = self.search_var.get().strip()
        records = database.tum_kayitlari_getir(search_term)
        for row in records:
            ad = row[1] if row[1] else "Kayıtsız"
            soyad = row[2] if row[2] else ""
            self.history_tree.insert("", tk.END, values=(row[0], ad, soyad, row[3], row[4], row[5]))

    def refresh_users_table(self):
        for item in self.users_tree.get_children():
            self.users_tree.delete(item)
        
        users = database.tum_personeli_getir()
        for row in users:
            self.users_tree.insert("", tk.END, values=(row[0], row[1], row[2], row[3]))

    def delete_selected_record(self):
        selected = self.history_tree.selection()
        if not selected:
            messagebox.showwarning("Uyarı", "Lütfen silmek istediğiniz kaydı tablodan seçin.")
            return
        
        cevap = messagebox.askyesno("Onay", "Seçili kaydı silmek istediğinize emin misiniz?")
        if cevap:
            item = self.history_tree.item(selected[0])
            kayit_id = item['values'][0]
            database.kaydi_sil(kayit_id)
            self.refresh_history_table()
            self.refresh_live_table()
            self.refresh_dashboard()
            self.status_var.set("Kayıt başarıyla silindi.")

    def delete_all_history(self):
        cevap = messagebox.askyesno("Dikkat", "TÜM geçmiş geçiş kayıtları silinecek! Bu işlem geri alınamaz. Emin misiniz?")
        if cevap:
            database.tum_gecmisi_sil()
            self.refresh_history_table()
            self.refresh_live_table()
            self.refresh_dashboard()
            self.status_var.set("Tüm geçmiş kayıtlar silindi.")

    def delete_selected_user(self):
        selected = self.users_tree.selection()
        if not selected:
            messagebox.showwarning("Uyarı", "Lütfen silmek istediğiniz kullanıcıyı seçin.")
            return
        
        cevap = messagebox.askyesno("Onay", "Seçili kullanıcıyı silmek istediğinize emin misiniz? (Kullanıcının geçmiş logları kalacaktır)")
        if cevap:
            item = self.users_tree.item(selected[0])
            kart_uid = item['values'][0]
            database.personel_sil(kart_uid)
            self.refresh_users_table()
            self.refresh_history_table() 
            self.refresh_live_table()
            self.refresh_dashboard()
            self.status_var.set("Kullanıcı başarıyla silindi.")

if __name__ == "__main__":
    main_root = tb.Window(themename="superhero")
    main_root.withdraw() # İlk başta ana pencereyi gizle
    
    login_top = tb.Toplevel(main_root)
    login_app = LoginWindow(login_top, main_root)
    
    # Logo yükleme
    try:
        icon_path = get_resource_path("logo.png")
        if os.path.exists(icon_path):
            from PIL import Image, ImageTk
            img = Image.open(icon_path)
            icon = ImageTk.PhotoImage(img)
            main_root.iconphoto(True, icon)
    except Exception as e:
        print(f"Logo yuklenemedi: {e}")
        
    main_root.mainloop()
