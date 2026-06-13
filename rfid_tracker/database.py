import sqlite3
import os

DB_NAME = "rfid_data.db"

def connect_db():
    """Veritabanına bağlanır veya yoksa oluşturur."""
    conn = sqlite3.connect(DB_NAME)
    return conn

def init_db():
    """Tabloları oluşturur."""
    conn = connect_db()
    cursor = conn.cursor()
    
    # Personel Tablosu
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Personel (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kart_uid TEXT UNIQUE NOT NULL,
            ad TEXT NOT NULL,
            soyad TEXT NOT NULL,
            departman TEXT
        )
    ''')
    
    # Giriş Çıkış Kayıtları Tablosu
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Kayitlar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kart_uid TEXT NOT NULL,
            tarih_saat DATETIME DEFAULT CURRENT_TIMESTAMP,
            islem_tipi TEXT NOT NULL,
            FOREIGN KEY (kart_uid) REFERENCES Personel(kart_uid)
        )
    ''')
    
    conn.commit()
    conn.close()

def personel_ekle(kart_uid, ad, soyad, departman=""):
    """Yeni personel ekler."""
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO Personel (kart_uid, ad, soyad, departman) VALUES (?, ?, ?, ?)",
                       (kart_uid, ad, soyad, departman))
        conn.commit()
        return True, "Personel eklendi."
    except sqlite3.IntegrityError:
        return False, "Bu kart zaten sisteme kayıtlı!"
    finally:
        conn.close()

def personel_bul(kart_uid):
    """Kart UID'sine göre personel bilgilerini getirir."""
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT ad, soyad, departman FROM Personel WHERE kart_uid=?", (kart_uid,))
    personel = cursor.fetchone()
    conn.close()
    return personel

def kayit_ekle(kart_uid, islem_tipi):
    """Giriş veya Çıkış kaydı ekler."""
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO Kayitlar (kart_uid, islem_tipi) VALUES (?, ?)",
                   (kart_uid, islem_tipi))
    conn.commit()
    conn.close()

def son_kayitlari_getir(limit=20):
    """Arayüzde göstermek için son kayıtları getirir."""
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT k.id, p.ad, p.soyad, k.islem_tipi, k.tarih_saat, k.kart_uid
        FROM Kayitlar k
        LEFT JOIN Personel p ON k.kart_uid = p.kart_uid
        ORDER BY k.tarih_saat DESC
        LIMIT ?
    ''', (limit,))
    kayitlar = cursor.fetchall()
    conn.close()
    return kayitlar

def tum_kayitlari_getir(arama_metni=""):
    """Tüm kayıtları getirir, arama_metni varsa isme, soyisme veya UID'ye göre filtreler."""
    conn = connect_db()
    cursor = conn.cursor()
    
    if arama_metni:
        arama_metni = f"%{arama_metni}%"
        cursor.execute('''
            SELECT k.id, p.ad, p.soyad, k.islem_tipi, k.tarih_saat, k.kart_uid
            FROM Kayitlar k
            LEFT JOIN Personel p ON k.kart_uid = p.kart_uid
            WHERE p.ad LIKE ? OR p.soyad LIKE ? OR k.kart_uid LIKE ?
            ORDER BY k.tarih_saat DESC
        ''', (arama_metni, arama_metni, arama_metni))
    else:
        cursor.execute('''
            SELECT k.id, p.ad, p.soyad, k.islem_tipi, k.tarih_saat, k.kart_uid
            FROM Kayitlar k
            LEFT JOIN Personel p ON k.kart_uid = p.kart_uid
            ORDER BY k.tarih_saat DESC
        ''')
    kayitlar = cursor.fetchall()
    conn.close()
    return kayitlar

def kaydi_sil(kayit_id):
    """Belirli bir geçiş kaydını siler."""
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM Kayitlar WHERE id=?", (kayit_id,))
    conn.commit()
    conn.close()

def tum_gecmisi_sil():
    """Tüm geçiş kayıtlarını siler."""
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM Kayitlar")
    conn.commit()
    conn.close()

def tum_personeli_getir():
    """Tüm personelleri liste halinde döndürür."""
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT kart_uid, ad, soyad, departman FROM Personel ORDER BY ad ASC")
    personeller = cursor.fetchall()
    conn.close()
    return personeller

def personel_sil(kart_uid):
    """Belirtilen kart_uid'ye sahip personeli siler. Kayıtları (logları) silinmez."""
    conn = connect_db()
    cursor = conn.cursor()
    # Logları silmiyoruz, Personel tablosundan siliyoruz.
    # Kayıtlar tablosundaki LEFT JOIN sebebiyle isimler artık "Kayıtsız" olarak görünecek.
    cursor.execute("DELETE FROM Personel WHERE kart_uid=?", (kart_uid,))
    conn.commit()
    conn.close()

def son_islem_tipini_getir(kart_uid):
    """Kullanıcının yaptığı son işlemi (Giriş/Çıkış) getirir."""
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT islem_tipi FROM Kayitlar 
        WHERE kart_uid=? 
        ORDER BY tarih_saat DESC LIMIT 1
    ''', (kart_uid,))
    kayit = cursor.fetchone()
    conn.close()
    if kayit:
        return kayit[0]
    return None

def istatistikleri_getir():
    """Gösterge paneli için özet verileri getirir."""
    conn = connect_db()
    cursor = conn.cursor()
    
    stats = {
        "icerideki_kisi": 0,
        "bugunku_gecis": 0,
        "toplam_personel": 0,
        "en_aktif": "Yok"
    }
    
    try:
        # Toplam Personel
        cursor.execute("SELECT COUNT(*) FROM Personel")
        stats["toplam_personel"] = cursor.fetchone()[0]
        
        # Bugünkü Geçiş
        cursor.execute("SELECT COUNT(*) FROM Kayitlar WHERE date(tarih_saat) = date('now', 'localtime')")
        stats["bugunku_gecis"] = cursor.fetchone()[0]
        
        # En Aktif Personel (Bugün)
        cursor.execute('''
            SELECT P.ad, P.soyad, COUNT(K.id) as gecis_sayisi
            FROM Kayitlar K
            LEFT JOIN Personel P ON K.kart_uid = P.kart_uid
            WHERE date(K.tarih_saat) = date('now', 'localtime')
            GROUP BY K.kart_uid
            ORDER BY gecis_sayisi DESC LIMIT 1
        ''')
        aktif = cursor.fetchone()
        if aktif and aktif[0]:
            stats["en_aktif"] = f"{aktif[0]} {aktif[1]}\n({aktif[2]} İşlem)"
        elif aktif:
            stats["en_aktif"] = f"Kayıtsız\n({aktif[2]} İşlem)"
            
        # İçerideki Kişi Sayısı (Son işlemi 'Giriş' olanlar)
        cursor.execute('''
            SELECT SUM(CASE WHEN islem_tipi = 'Giriş' THEN 1 ELSE 0 END) 
            FROM (
                SELECT islem_tipi 
                FROM Kayitlar 
                WHERE id IN (
                    SELECT MAX(id) FROM Kayitlar GROUP BY kart_uid
                )
            )
        ''')
        res = cursor.fetchone()[0]
        stats["icerideki_kisi"] = res if res else 0
    except Exception as e:
        print(f"İstatistik Hatası: {e}")
    finally:
        conn.close()
        
    return stats

if __name__ == "__main__":
    init_db()
    print(f"Veritabanı '{DB_NAME}' başarıyla oluşturuldu/kontrol edildi.")
