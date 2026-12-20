---
layout: base.njk
title: "The Build"
description: "How to build your own FlightTracker - the hardware you need, the electronics, wiring, and an official 3D-printable case."
permalink: "/build/"
og_type: "article"
og_title: "Build Your Own FlightTracker"
og_image: "/images/flight-tracker-case.jpg"
structured_data: |
  {
    "@context": "https://schema.org",
    "@type": "HowTo",
    "name": "Build a FlightTracker",
    "description": "How to build your own Raspberry Pi-powered flight tracker with an RGB LED matrix display.",
    "url": "https://flight-tracker.dev/build/",
    "image": "https://flight-tracker.dev/images/flight-tracker-case.jpg",
    "supply": [
      { "@type": "HowToSupply", "name": "Raspberry Pi (3B, 4B, or 5)" },
      { "@type": "HowToSupply", "name": "RGB LED Matrix Panel - 32×64, 1:16 scan rate" },
      { "@type": "HowToSupply", "name": "Adafruit RGB Matrix Bonnet for Raspberry Pi (or a compatible adapter such as the Seengreat RGB Matrix HAT)" },
      { "@type": "HowToSupply", "name": "5V 8A power supply" }
    ],
    "step": [
      { "@type": "HowToStep", "name": "Get the hardware", "text": "Acquire a Raspberry Pi, a 32×64 1:16 scan rate RGB LED matrix panel, an Adafruit RGB Matrix Bonnet, and a 5V 8A power supply." },
      { "@type": "HowToStep", "name": "Connect the bonnet", "text": "Plug the RGB Matrix Bonnet onto the Raspberry Pi GPIO header and connect the matrix panel to the bonnet." },
      { "@type": "HowToStep", "name": "Wire power", "text": "Connect the 5V power supply to the bonnet only. Do not use a separate USB power supply - the bonnet powers the Pi." },
      { "@type": "HowToStep", "name": "Optional: solder bridge for quality", "text": "For best display quality on Pi 3/4/Zero, solder a bridge between pins 4 and 18 on the bonnet." },
      { "@type": "HowToStep", "name": "3D-print a case", "text": "Download the official 3D-printable case from Printables and print it, or design your own enclosure." },
      { "@type": "HowToStep", "name": "Install the software", "text": "Flash FlightTracker OS from flight-tracker.dev/os/ or follow the install guide at flight-tracker.dev/install/." }
    ]
  }
---

<div class="status-bar">
  <div class="status-item"><a href="#shopping-list" class="text-black">What to buy</a></div>
  <div class="status-item"><a href="#screen-quality" class="text-black">Screen quality</a></div>
  <div class="status-item"><a href="#case" class="text-black">3D printed case</a></div>
  <div class="status-item"><a href="#optional-extras" class="text-black">Optional extras</a></div>
  <div class="status-item"><a href="#circuits" class="text-black">Circuits</a></div>
</div>

<section id="shopping-list" class="border-bottom">
  <div class="container">
    <h1 class="section-title">What to buy</h1>

    <div class="narrative">
      <p>If you're considering building one of these, there are some must-haves and some optional extras. How you put it in a case I'll leave up to you.</p>
    </div>
    
    <h3 class="section-title">Shopping list</h3>
    <div class="narrative">
      <p class="lead">A Raspberry Pi.<a href="https://www.raspberrypi.com/" target="_blank"><img src="/images/Raspberry_Pi_Logo.svg" alt="Raspberry Pi logo" width="20" class="mx-2"></a></p>
      <p>FlightTracker has been tested on:</p>
        <ul>
            <li>RPi Zero W 2</li>
            <li>RPi 2B</li>
            <li>RPi 3B</li>
            <li>RPi 4B</li>
            <li>RPi 5</li>
            <li><strong>
                The Pi Zero is a little too under powered to run all this without flickering, so I'd always recommend a more powerful model.
            </strong></li>
        </ul>

      <div class="alert alert-warning border-warning border-2" role="alert">
        <p class="mb-0">If your device isn't on this list and you're feeling brave, give it a shot and let me know if FlightTracker works</p>
      </div>

      <p>And the following bits for the display:</p>
      
        <ul>
            <li>
                <a href="https://shop.pimoroni.com/products/rgb-led-matrix-panel?variant=42312764298">
                    RGB LED Matrix Panel - 32x64 - 1:16 Scan Rate
                </a>
            </li>
            <li>
                <a href="https://shop.pimoroni.com/products/adafruit-rgb-matrix-bonnet-for-raspberry-pi?variant=2257849155594">
                    Adafruit RGB Matrix Bonnet for Raspberry Pi
                </a>
                <ul>
                    <li><i>We now also support the Seengreat RGB Matrix adaptors. Select "Regular" during the install process</i></li>
                </ul>
            </li>
            <li>
                <a href="https://www.amazon.co.uk/gp/product/B01DPXDB04/">
                    Power supply (5V 8A)
                </a>
            </li>
        </ul>
      
        <p>There are cheaper alternatives to be found on the likes of AliExpress for most of the above, but if you want something to work first time I recommend going to a reputable retailer. In the UK I try and use <a href="https://shop.pimoroni.com/">Pimoroni</a> where possible. If you do insist on buying from elsewhere make certain it's a 1:16 scan rate screen your buying; it should have <code>16S</code> printed on its somewhere, avoid panels that say <code>32S</code>.</p>

        <p>
            Plug everything together and you'll be ready to get the code running.
        </p>

        <div class="alert alert-danger" role="alert">
          <div class="row g-3 align-items-start">
            <div class="col-auto">
              <div style="font-size: 1.5em;">⚠️</div>
            </div>
            <div class="col">
              <p class="mb-0">Do not plug a USB power supply into your Pi at the same time as the RGB Matrix Bonnet's power supply. This can fry your Raspberry Pi. You only need the power connection that goes to the bonnet - it will supply power to the Pi as well.</p>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-header">Connecting the bonnet to the Raspberry Pi</div>
          <div class="card-body p-2 bg-black">
            <img src="/images/bonnet_connection.jpg" alt="Connecting the RGB matrix bonnet to the Raspberry Pi" loading="lazy" class="w-100 d-block">
          </div>
          <div class="card-footer text-muted small">Image courtesy of <a href="https://shop.pimoroni.com/">Pimoroni</a></div>
        </div>
    </div>
  </div>
</section>

<section id="screen-quality" class="border-bottom">
  <div class="container">
    <h2 class="section-title">Getting the best performance from the screen</h2>
    <div class="narrative">
        <p>
            If you're running the code on a Raspberry Pi 5 you can ignore this. For everyone else I recommend soldering a small bridge between the <code>4 (OE)</code> and <code>18</code> pin on the bonnet, <a href="https://learn.adafruit.com/adafruit-rgb-matrix-bonnet-for-raspberry-pi/matrix-setup#configure-for-quality-slash-convenience-3201054" target="_blank">as per the guide.</a> It increases the quality by using the sound card to perform some
            of the data signalling, however this also means you can no longer use your sound card whilst the bonnet is plugged in.
        </p>

        <p>
            When installing the software you will be asked whether you soldered this connection.
        </p>

        <div class="card">
          <div class="card-header">Solder bridge location for best display quality</div>
          <div class="card-body p-2 bg-black">
            <img src="/images/led_matrices_gpios.jpg" alt="Solder bridge location for best quality" loading="lazy" class="w-100 d-block">
          </div>
          <div class="card-footer text-muted small">Image courtesy of <a href="https://adafruit.com/">Adafruit</a></div>
        </div>

    </div>
  </div>
</section>

<section id="case" class="border-bottom">
  <div class="container">
    <h2 class="section-title">3D printed case</h2>
    <div class="narrative">
        <p>There's an official 3D-printable case for FlightTracker, designed for the 64×32 HUB75 RGB LED matrix (4mm pitch) from the shopping list above.</p>
        <ul>
            <li>Works with any Raspberry Pi model - full-size boards (Pi 3, 4, 5)</li>
            <li>Two-piece interlocking design, prints on a normal-sized print bed</li>
            <li>Built-in tabs hold the matrix securely - no extra fixings needed</li>
            <li>OpenSCAD source available, so it's fully customisable</li>
            <li>Licensed CC BY-NC 4.0 (non-commercial)</li>
        </ul>
        <p>Download the ready-to-print files or grab the OpenSCAD source:</p>
        <ul>
            <li><a href="https://www.printables.com/model/1820229-flight-tracker-screen-for-raspberry-pi-any-model-6">Printables - download the STL files and view the assembly instructions</a></li>
            <li><a href="https://github.com/ColinWaddell/FlightTracker-Case">GitHub - OpenSCAD source </a></li>
        </ul>

        <div class="card">
          <div class="card-body p-2 bg-black">
            <img src="/images/flight-tracker-case.jpg" alt="FlightTracker in the 3D printed case" loading="lazy" class="w-100 d-block">
          </div>
          <div class="card-header">FlightTracker in the 3D printed case</div>
        </div>
    </div>
  </div>
</section>

<section id="optional-extras" class="border-bottom">
  <div class="container">
    <h2 class="section-title">Optional extras</h2>
    <div class="narrative">
      <p>Everything after this point is <strong>not needed</strong> if you just want to build your own FlightTracker.</p>
      <p>A couple of people I know bought all the parts above, then got stuck because they wanted to make the "perfect" version of it.</p>
      <p>What follows is how I built mine. Don't treat it as a blueprint; it's just here for inspiration.</p>
    </div>

    <h3 class="section-title">Toggle switch and power LED</h3>
    
    <div class="narrative">
        <p>
            When you put the device in a case it's nice to have a power switch on the side to toggle the device on and off. I use the following switch, which has a built-in LED to show when the device is powered.
        </p>
        <ul>
            <li>
                <a href="https://uk.farnell.com/nkk-switches/m2112tcw01/toggle-switch-1pole-red-led/dp/1187767">
                    Toggle switch with LED
                </a>
            </li>
        </ul>

        <div class="card mb-3">
          <div class="card-header">Toggle switch with built-in power LED</div>
          <div class="card-body p-2 bg-black">
            <img src="/images/blog/switch-light.jpg" alt="Toggle switch with LED light" loading="lazy" class="w-100 d-block">
          </div>
        </div>

        <h4>Simple wiring</h4>
        <p>The simple version is to wire power via the switch and hook the 5V directly to the LED. This is how it was originally wired in these pictures. You'll need to put a current limiting resistor between the LED and the 5V line. I think I went with around <code>330R</code>.</p>

        <div class="row g-3">
          <div class="col-md-6">
            <div class="card h-100">
              <div class="card-header">Simple switch and LED wiring</div>
              <div class="card-body p-2 bg-black">
                <img src="/images/simple_wiring.jpg" alt="Simple wiring of a power switch and LED directly to the 5v supply" loading="lazy" class="w-100 d-block">
              </div>
            </div>
          </div>
          <div class="col-md-6">
            <div class="card h-100">
              <div class="card-header">Internals in the case</div>
              <div class="card-body p-2 bg-black">
                <img src="/images/internals-in-case.jpg" alt="The FlightTracker electronics fitted inside the case" loading="lazy" class="w-100 d-block">
              </div>
            </div>
          </div>
        </div>

        <h4>Blinky LED</h4>
        <p>If you want that LED to blink when the device is searching for flights I recommend driving the LED indirectly via a transistor to avoid asking too much of the GPIO output.</p>

        <div class="card mb-3">
          <div class="card-header">Wiring pin <code>25</code> of the Pi to the LED driver</div>
          <div class="card-body p-2 bg-black">
            <a href="/images/blog/blinky_wiring.jpeg">
              <img src="/images/blog/blinky_wiring.jpeg" alt="Blinky LED wiring" loading="lazy" class="w-100 d-block">
            </a>
          </div>
        </div>

        <p>I used the same <code>330R</code> resistor with an <a href="https://www.tindie.com/products/jeremycook/ez-fan2-tiny-raspberry-pi-fan-controller/">EZ Fan2 Tiny Raspberry Pi Fan Controller</a> by <a href="https://jeremyscook.com/">Jeremy Cook</a>. That gives you something like the following circuit to light up the LED.</p>

        <div class="card">
          <div class="card-header">Driving an LED indirectly via a transistor</div>
          <div class="card-body p-2 bg-black">
            <img src="/images/led_driver.png" alt="Circuit diagram showing how to drive an LED indirectly via a transistor" loading="lazy" class="w-100 d-block">
          </div>
        </div>

        <div class="narrative mb-4">
            <p><em>Looking for a way to contribute? I'd love some better instructions and illustrations of the various ways to wire up a FlightTracker box.</em></p>
        </div>
  </div>
</section>

<section id="circuits" class="border-bottom">
  <div class="container">
    <h2 class="section-title">Detailed circuits and illustrations</h2>
    <div class="narrative">
        <p>There aren't any. At the moment anything beyond the basic wiring is up to the person putting this together. Honestly, I find it difficult to know the amount of detail someone needs to wire something up if this is their first foray into a little bit of wiring. Do I need to explain how to use prototyping board?</p>

        <p>I could maybe have my arm twisted to release a dev board with everything pre-wired and you just
        plug in a Pi and a screen.</p>

        <p>If you've got strong feelings about this then raise an issue at GitHub and we can figure out what the
        minimum viable level of documentation here should be.</p>
    </div>
  </div>
</section>

<section>
  <div class="container">
    <h2 class="section-title">Next steps</h2>
    <div class="narrative">
      <p>Once you've got the hardware sorted, flash <a href="/os/">FlightTracker OS</a> - the pre-built image, no command line required - or follow the <a href="/install/">installation guide</a> to use the quick installer.</p>
    </div>
  </div>
</section>