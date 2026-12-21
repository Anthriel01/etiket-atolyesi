import { Dialog } from "@/ui/Dialog";

const SECTIONS: [string, [string, string][]][] = [
  [
    "Kutular",
    [
      ["Sürükle", "Boş yerde yeni kutu çizer"],
      ["Shift + sürükle", "Başka bir kutunun üstünde de çizer"],
      ["Kutuyu sürükle", "Taşır; kenarından ya da köşesinden boyutlandırır"],
      ["Tekrar tıkla", "Üst üste kutularda alttakini seçer"],
      ["1 – 9", "Grup seçer; kutu seçiliyse grubunu değiştirir"],
      ["Gruba atadığın tuş", "İmlecin yerine o gruptan hazır kutu koyar"],
      ["C", "Önceki görselin kutularını kopyalar"],
      ["V", "Önceki etiketli kareyle bu karenin arasındaki boş kareleri doldurur"],
      ["G", "Yeni grup adı yaz"],
      ["Shift + oklar", "Seçili kutuyu 1 piksel kaydırır"],
      ["Del", "Seçili kutuyu siler"],
      ["Esc", "Çizimi iptal eder, seçimi bırakır"],
      ["Ctrl + Z", "Geri alır"],
      ["Ctrl + Shift + Z", "Yineler"],
    ],
  ],
  [
    "Görseller",
    [
      ["Enter", "Tamam işaretler ve sonrakine geçer"],
      ["T", "Tamam işaretini açar ya da kaldırır"],
      ["D ya da →", "Sonraki görsel"],
      ["A ya da ←", "Önceki görsel"],
      ["L", "Görsel listesini açar ya da kapatır"],
    ],
  ],
  [
    "Görünüm",
    [
      ["Tekerlek", "İmlecin olduğu yere yakınlaştırır"],
      ["Space + sürükle", "Kaydırır (orta tuşla da olur)"],
      ["Z", "Seçili kutuya yakınlaşır"],
      ["F", "Görseli ekrana sığdırır"],
      ["+ / −", "Yakınlaştırır, uzaklaştırır"],
    ],
  ],
];

export function HelpDialog({ onClose }: { onClose: () => void }) {
  return (
    <Dialog title="Kısayollar" onClose={onClose}>
      {SECTIONS.map(([title, rows]) => (
        <section key={title} className="mb-5 last:mb-0">
          <h3 className="mb-1 font-semibold">{title}</h3>
          <dl className="grid grid-cols-[150px_1fr] gap-x-4 gap-y-1 text-[14px]">
            {rows.map(([keys, what]) => (
              <div key={keys} className="contents">
                <dt className="text-pen">{keys}</dt>
                <dd>{what}</dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </Dialog>
  );
}
