#include <SPI.h>
#include <MFRC522.h>

#define RST_PIN         9           // RC522 Reset pini
#define SS_PIN          10          // RC522 SDA (SS) pini

MFRC522 mfrc522(SS_PIN, RST_PIN);   // MFRC522 nesnesini oluştur

void setup() {
  Serial.begin(9600);   // Bilgisayar ile seri haberleşmeyi başlat
  while (!Serial);      // Seri portun açılmasını bekle
  SPI.begin();          // SPI veriyolunu başlat
  mfrc522.PCD_Init();   // MFRC522'yi başlat
  Serial.println("Sistem Hazir. Lutfen RFID Kartinizi Okutun...");
}

void loop() {
  // Yeni bir kart okundu mu?
  if ( ! mfrc522.PICC_IsNewCardPresent()) {
    return;
  }

  // Kartın UID'si başarıyla okundu mu?
  if ( ! mfrc522.PICC_ReadCardSerial()) {
    return;
  }

  // Okunan UID'yi seri porta yazdır (Python programı bu formatı bekliyor)
  Serial.print("UID:");
  for (byte i = 0; i < mfrc522.uid.size; i++) {
    // Hex formatında yazdır
    Serial.print(mfrc522.uid.uidByte[i] < 0x10 ? "0" : "");
    Serial.print(mfrc522.uid.uidByte[i], HEX);
  }
  Serial.println(); // Alt satıra geç

  // Aynı kartın defalarca okunmasını engellemek için kartı durdur
  mfrc522.PICC_HaltA();
  
  delay(1000); // 1 saniye bekle
}
