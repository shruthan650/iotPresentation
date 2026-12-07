// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
// SLIDE CONTENT — transcribed verbatim from pptContent/Lightweight Cryptography Presentation Plan.pdf (21 slides).
// Source of truth is the PDF; do not paraphrase here. Inline markup understood by the renderer:
//   _{x}  subscript        ^{x}  superscript        *x*  italic
// A bullet is { label, text, sub?: [ ... ] }. `diagram` names a painter in src/slides/diagrams.js that illustrates
// ONLY content stated on the slide (the PDF's "Visual cue" lines are kept in `cue`).
// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
export const SLIDES = {
  1: {
    title: 'Traditional Internet vs. IoT Security Protocol Stacks',
    bullets: [
      { label: 'Layered Stack Comparison:', text: 'Contrasts standard Internet protocols (HTTPS, TLS, IP/IPSec/HIP, MAC, PHY) against IoT equivalents (CoAPs, DTLS, IP/IPSec/HIP, MAC, PHY).' },
      { label: 'Avoiding Redundant Overhead:', text: 'Smart objects select only necessary layer protections rather than running all layers simultaneously, conserving energy and memory.' },
      { label: 'Limitations of Link-Layer Security:', text: 'PHY/MAC security (e.g., IEEE 802.15.4) protects only hop-by-hop; dynamic multi-hop wireless routing demands end-to-end protection at upper layers.' },
    ],
    cue: 'Include the side-by-side protocol stack comparison table (IoT vs. Traditional Internet layers).',
    diagram: 'protocolStacks',
  },
  2: {
    title: 'Network-Layer Security — IPSec & Host Identity Protocol (HIP)',
    bullets: [
      { label: 'IPSec Protocols (AH & ESP):', text: 'Provides packet-level confidentiality, integrity, origin authentication, and anti-replay via Authentication Header (AH) and Encapsulated Security Payload (ESP).' },
      { label: 'Constrained-Node Challenges:', text: 'Standard IKE key exchange relies on heavy asymmetric cryptography; extra headers require 6LoWPAN-style compression, and static VPN configs hinder dynamic IoT deployment.' },
      { label: 'Host Identity Protocol (HIP):', text: 'Decouples host locator (IP) from host identifier using public-key Host Identities (HI) and 128-bit Host Identity Tags (HIT), supporting mobility and multi-homing.' },
    ],
  },
  3: {
    title: 'Transport-Layer Security — TLS vs. DTLS in IoT',
    bullets: [
      { label: 'Why DTLS Over TLS:', text: 'TCP suffers over lossy, variable-delay wireless links; Datagram TLS (DTLS) runs over UDP and is standardized to secure CoAP (*coaps* URIs).' },
      { label: 'Core Advantages:', text: 'Enables fine-grained, application-controlled security setup while reusing mature TLS design experience.' },
      { label: 'IoT Deployment Hurdles:', text: 'Handshake fragmentation requires 6LoWPAN compression; intermediate proxies break strict end-to-end security, border security gateways are needed against flooding/replay attacks, and point-to-point associations lack native multicast support.' },
    ],
  },
  4: {
    title: 'Application-Layer Security & End-to-End Trade-offs',
    bullets: [
      { label: 'True End-to-End Protection:', text: 'Securing payloads directly at the application layer bypasses hop-by-hop trust dependencies on intermediate proxies or gateways.' },
      { label: 'Efficiency & Advanced Features:', text: 'Eliminates per-packet transport/IP header overhead, simplifies multicast delivery, and enables in-network encrypted data aggregation (homomorphic encryption).' },
      { label: 'Candidate Protocols & Drawbacks:', text: 'Standards like S/MIME and SRTP can secure application data, but limited IoT standardization reduces code reuse and increases developer complexity.' },
    ],
  },
  5: {
    title: 'IoT Growth & Resource-Constrained Smart Objects',
    bullets: [
      { label: 'IoT Scale:', text: 'Rapid expansion of the Internet of Things connects billions of smart objects to the existing Internet.' },
      { label: 'Hardware Limitations:', text: 'Smart objects are tiny computing devices defined by low computational power, minimal memory/storage, and limited battery life.' },
      { label: 'Inadequacy of Conventional Ciphers:', text: 'Standard algorithms like the Advanced Encryption Standard (AES) are too heavy for strict resource-constrained environments where security remains vital.' },
    ],
  },
  6: {
    title: 'Defining Lightweight Cryptography (LWC)',
    bullets: [
      { label: '"Lightweight" ≠ "Weak":', text: 'Does not imply compromised cryptographic protection; refers to ciphers engineered for a smaller footprint, lower energy consumption, and low computational demands.' },
      { label: 'Core Design Objective:', text: 'Deliver sufficient cryptographic security tailored to ubiquitous, resource-restricted devices.' },
      { label: 'The LWC Trilemma:', text: 'Every cipher must carefully balance trade-offs among security level, cost (area/memory), and performance (speed/power).' },
    ],
    diagram: 'trilemma',
  },
  7: {
    title: 'LWC Landscape & Presentation Roadmap',
    bullets: [
      { label: 'Conventional vs. Lightweight Context:', text: 'Contrasts LWC primitives against classical ciphers (such as AES) used in standard Internet protocols like IPSec and TLS.' },
      { label: 'Taxonomy of LWC Primitives:', text: 'Spans symmetric ciphers, asymmetric ciphers, cryptographic hash functions, and privacy homomorphism.' },
      { label: 'Focus of This Session:', text: 'Identifying practical symmetric encryption algorithms best suited for real-world IoT deployments.' },
    ],
  },
  8: {
    title: 'Fundamentals of Symmetric-Key Cryptography',
    bullets: [
      { label: 'Single Shared Secret:', text: 'Uses the exact same cryptographic key (*k*) for both plaintext encryption and ciphertext decryption.' },
      { label: 'Communication Workflow:', text: 'Sender transforms plaintext *m* into ciphertext *c* = E_{k}{*m*} across an untrusted network; receiver recovers *m* = D_{k}{*c*} using the shared key.' },
      { label: 'IoT Relevance:', text: 'Lower computational overhead compared to asymmetric schemes makes symmetric ciphers the primary choice for constrained nodes.' },
    ],
    cue: 'Include the symmetric communication flow diagram (m → Ek{m} → c → Network → Dk{c} → m).',
    diagram: 'symmetricFlow',
  },
  9: {
    title: 'Block Ciphers vs. Stream Ciphers',
    bullets: [
      { label: 'Block Ciphers:', text: 'Operate on fixed-length groups of bits (blocks); require padding when plaintext length is not an exact multiple of the block size (e.g., AES).' },
      { label: 'Stream Ciphers:', text: 'Encrypt plaintext digits (bits or bytes) one at a time by combining them with a pseudorandom cipher digit stream (keystream).' },
      { label: 'Design Role in LWC:', text: 'Most standardized and prominent lightweight primitives discussed in IoT literature are lightweight block ciphers.' },
    ],
    diagram: 'blockVsStream',
  },
  10: {
    title: 'Key Design Goals for Lightweight Symmetric Ciphers',
    bullets: [
      { label: 'Minimal Memory & Code Footprint:', text: 'Avoiding large lookup tables, S-boxes, or heavy pre-computations to fit inside tiny microcontroller memories.' },
      { label: 'Simple Arithmetic & Bitwise Operations:', text: 'Relying on basic CPU instructions—XOR, modular addition, and bit shifts/rotations—to minimize energy per bit.' },
      { label: 'On-the-Fly Key Scheduling:', text: 'Deriving round subkeys dynamically during execution rather than storing expanded keys in RAM.' },
    ],
  },
  11: {
    title: 'Tiny Encryption Algorithm (TEA) — Architecture & Design',
    bullets: [
      { label: 'Core Parameters:', text: 'Block cipher operating on a 64-bit data block (split into two 32-bit unsigned integers) with a 128-bit key.' },
      { label: 'Ultra-Simple Operations:', text: 'Uses exclusively basic 32-bit arithmetic—addition, XOR, and bit shifts—requiring only a few lines of code.' },
      { label: 'No Lookup Tables:', text: 'Relies on a large number of iterations instead of preset tables or long setup times, yielding an exceptionally small footprint for smart objects and wireless sensors.' },
    ],
    diagram: 'teaBlock',
  },
  12: {
    title: 'TEA Weaknesses & Evolution (XTEA and Variants)',
    bullets: [
      { label: 'Equivalent Keys Vulnerability:', text: 'Original TEA suffered from equivalent keys, reducing its effective cryptographic key strength from 128 bits down to 126 bits.' },
      { label: 'Extended TEA (XTEA):', text: 'Redesigns the key schedule to eliminate equivalent keys while requiring two fewer additions, making XTEA slightly faster.' },
      { label: 'TEA Cipher Family:', text: 'Further adaptations tailored for varying constraints include XXTEA, Block TEA, Speed TEA, and Tiny XTEA.' },
    ],
  },
  13: {
    title: 'Scalable Encryption Algorithm (SEA) — Parameterized Design',
    bullets: [
      { label: 'Target Environment:', text: 'Engineered specifically for small embedded applications with severely limited processing power and throughput demands.' },
      { label: 'Parametric Flexibility (SEA_{n,b}):', text: 'Plaintext size (*n*), key size (*n*), and processor word size (*b*) are configurable parameters, subject only to *n* being a multiple of 6*b*.' },
      { label: 'Cross-Platform Adaptability:', text: 'Allows tailoring security levels (via key size) and word alignment across diverse processors (e.g., 8-bit vs. 32-bit microcontrollers).' },
    ],
  },
  14: {
    title: 'SEA — Advantages, Trade-offs & TEA vs. SEA Recap',
    bullets: [
      { label: 'Key Advantage:', text: 'Features "on-the-fly" key derivation, eliminating memory overhead for precomputed round subkeys.' },
      { label: 'Main Disadvantage:', text: 'Explicitly trades space for time—lower memory usage comes at the cost of extra execution cycles, which impacts low-power CPUs.' },
      { label: 'Takeaway Contrast:', text: 'TEA prioritizes minimal code size and fast basic operations, whereas SEA prioritizes word-size scalability across embedded architectures.' },
    ],
  },
  15: {
    title: 'PRESENT Cipher — Hardware-Oriented SPN Design',
    bullets: [
      { label: 'Structure & Parameters:', text: 'Ultra-lightweight block cipher built on a Substitution-Permutation Network (SPN), processing 64-bit blocks with 80-bit or 128-bit keys.' },
      { label: 'Hardware Efficiency:', text: 'Designed for extreme compactness, low power draw, and high chip efficiency in constrained hardware.' },
      { label: 'International Standard:', text: 'Standardized under ISO/IEC 29192-2:2012 as a benchmark block cipher for lightweight cryptography.' },
    ],
  },
  16: {
    title: 'PRESENT — 31-Round Internal Structure',
    bullets: [
      { label: 'Round Operations (31 Rounds):', text: 'Each round executes three lightweight stages:', sub: [
        { label: '*Key-Mixing:*', text: 'Bitwise XOR with round subkey derived via a 61-bit rotation key schedule.' },
        { label: '*Substitution Layer:*', text: '16 parallel 4-bit input by 4-bit output (4×4) S-boxes.' },
        { label: '*Permutation Layer:*', text: 'Bit-level wire-crossing permutation ideal for hardware routing.' },
      ] },
      { label: 'Post-Whitening Step:', text: 'After round 31, a final XOR operation is applied using the 32nd round subkey.' },
    ],
    diagram: 'presentRound',
  },
  17: {
    title: 'HIGHT Cipher — Generalized Feistel Architecture',
    bullets: [
      { label: 'Overview:', text: 'HIGh security and lightweigHT (HIGHT) block cipher utilizing a generalized Feistel network structure.' },
      { label: 'Cipher Parameters:', text: 'Processes 64-bit data blocks using a 128-bit secret key across 32 rounds.' },
      { label: 'Target Domain:', text: 'Tailored specifically for low-resource hardware implementations requiring high efficiency and low gate count.' },
    ],
    diagram: 'feistel',
  },
  18: {
    title: 'HIGHT — Operations & On-the-Fly Key Schedule',
    bullets: [
      { label: 'Hardware-Friendly Primitives:', text: 'Relies solely on elementary byte-oriented operations: bitwise XOR, addition modulo 2^{8}, and bitwise rotations.' },
      { label: 'Dynamic Subkey Generation:', text: 'Key schedule generates round subkeys on the fly during *both* encryption and decryption phases, avoiding subkey storage registers.' },
      { label: 'Presenter 4 Summary:', text: 'PRESENT excels via compact 4-bit S-boxes and bit permutations (SPN), while HIGHT excels via simple mod-2^{8} arithmetic in a Feistel network.' },
    ],
  },
  19: {
    title: 'When to Choose LWC Over Conventional Ciphers (AES)',
    bullets: [
      { label: 'Complementary, Not a Replacement:', text: 'LWC algorithms are not intended to supersede AES for general-purpose Internet security.' },
      { label: 'Three Ideal Deployment Scenarios:', text: '', sub: [
        { label: '', text: 'Only a *moderate security level* is required (shorter keys are acceptable).' },
        { label: '', text: 'Encryption is applied to *small data payloads* rather than bulk data streams.' },
        { label: '', text: '*Hardware area* and *power consumption* are stricter constraints than raw throughput speed.' },
      ] },
    ],
  },
  20: {
    title: 'Hardware vs. Software Evaluation Metrics',
    bullets: [
      { label: '8-Bit Microcontroller Reality:', text: 'Devices like Atmel AVR have tight limits on CPU cycles, RAM, and flash storage; simple, compact ciphers run faster and drain less battery.' },
      { label: 'Hardware Metric — Gate Equivalents (GEs):', text: 'Measures physical silicon chip area required for hardware implementation (critical for RFID tags and ASICs).' },
      { label: 'Software Metric — Code Size (Bytes):', text: 'Measures ROM/flash memory footprint required for microcontroller firmware implementation.' },
    ],
  },
  21: {
    title: 'Comparative Summary Matrix & Conclusion',
    table: {
      head: ['Algorithm', 'Structure', 'Block Size', 'Key Size', 'Rounds', 'Key Feature / Target'],
      rows: [
        ['TEA / XTEA', 'Feistel (ARX)', '64 bits', '128 bits', '64 (32 cycles)', 'No lookup tables; ultra-small software code'],
        ['SEA_{n,b}', 'Feistel', '*n* (multiple of 6*b*)', '*n* bits', 'Variable', 'Scalable word size; on-the-fly key schedule'],
        ['PRESENT', 'SPN', '64 bits', '80 / 128 bits', '31 (+1 whitening)', 'ISO/IEC 29192-2; compact 4×4 S-box hardware'],
        ['HIGHT', 'Gen. Feistel', '64 bits', '128 bits', '32', 'Mod 2^{8} ops; on-the-fly enc/dec subkeys'],
      ],
    },
    bullets: [
      { label: 'Final Conclusion:', text: 'Selecting the optimal IoT cipher depends on matching hardware gate equivalents (GEs), software code size (bytes), and energy budgets to the target smart device.' },
    ],
  },
};

/** Slides of one presenter, in order, each with its global number. */
export function slidesFor(presenter) {
  const [a, b] = presenter.slides;
  const out = [];
  for (let n = a; n <= b; n++) out.push({ n, ...SLIDES[n] });
  return out;
}
