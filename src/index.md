---
layout: base.njk
title: "FlightTracker - Raspberry Pi Flight Tracker"
description: "A Raspberry Pi-powered RGB LED matrix that shows you what aircraft and satellites are overhead. Build your own with FlightTracker OS - no command line required."
permalink: "/"
og_type: "website"
og_title: "Raspberry Pi Flight Tracker"
og_image: "/images/carousel/flight-tracker-01.jpg"
structured_data: |
  {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    "name": "FlightTracker",
    "operatingSystem": "Raspberry Pi OS",
    "applicationCategory": "MakerApplication",
    "description": "A Raspberry Pi-powered RGB LED matrix that shows you what aircraft and satellites are overhead.",
    "url": "https://flight-tracker.dev/",
    "downloadUrl": "https://github.com/ColinWaddell/FlightTracker",
    "offers": {
      "@type": "Offer",
      "price": "0",
      "priceCurrency": "GBP"
    },
    "author": {
      "@type": "Person",
      "name": "Colin Waddell",
      "url": "https://colinwaddell.com"
    },
    "license": "https://www.gnu.org/licenses/gpl-3.0.html",
    "image": "https://flight-tracker.dev/images/carousel/flight-tracker-01.jpg"
  }
---

<section class="hero border-bottom">
  <div class="container">
    <div class="row align-items-center g-4 hero-headline">
      <div class="col-12 col-lg-9">
        <h1>FlightTracker<br/><span class="yellow">What's that up there?</span></h1>
      </div>
      <div class="col-12 col-lg-3 text-lg-end">
        <img src="/images/logo.png" alt="{{ site.name }}" class="hero-logo pb-3" />
      </div>
    </div>
    <div class="row align-items-center g-4">
      <div class="col-lg-12">
        <div class="hero-carousel" id="hero-carousel">
          <div class="hero-carousel-slides">
            <div class="hero-carousel-slide active" data-type="image">
              <img src="/images/carousel/flight-tracker-01.jpg" alt="FlightTracker displaying live aircraft data on an RGB LED matrix" />
            </div>
            <div class="hero-carousel-slide" data-type="image">
              <img src="/images/carousel/flight-tracker-02.jpg" alt="FlightTracker showing the idle weather screen on an RGB LED matrix" />
            </div>
          </div>
          <button class="hero-carousel-prev" aria-label="Previous slide">&lsaquo;</button>
          <button class="hero-carousel-next" aria-label="Next slide">&rsaquo;</button>
          <div class="hero-carousel-dots">
            <button class="hero-carousel-dot active" aria-label="Go to slide 1"></button>
            <button class="hero-carousel-dot" aria-label="Go to slide 2"></button>
          </div>
        </div>
      </div>
    </div>
    <div class="row align-items-center g-4">
      <div class="col-lg-12">
        <div class="hero-text mt-3">
          <p>A Raspberry Pi-powered RGB LED matrix that shows you what aircraft and satellites are overhead.</p>
          <p>FlightTracker takes live aircraft data, works out what is nearby, and displays it on a 64x32 RGB LED matrix. When there is nothing overhead, it can show the time, weather, temperature, rainfall, or satellite passes.</p>
          <p>This site will show you what you need to build your own and get the software installed. An <a href="https://www.printables.com/model/1820229-flight-tracker-screen-for-raspberry-pi-any-model-6" target="_blank">official 3D-printable case</a> is also available - see the build page for details.</p>
          <div class="hero-actions">
            <a href="/build/" class="btn btn-yellow me-sm-3"><span class="btn-label">Hardware</span><span class="btn-subtext">Build your own</span></a>
            <a href="/os/" class="btn btn-orange me-sm-3"><span class="btn-label">FlightTracker OS</span><span class="btn-subtext">No command line required</span></a>
            <a href="/install/" class="btn btn-dark"><span class="btn-label">Software</span><span class="btn-subtext">Install and configure</span></a>
          </div>
        </div>
      </div>
    </div>
  </div>
</section>

<section class="border-bottom">
  <div class="container">
    <h2 class="section-title">FlightTracker OS</h2>

    <div class="row g-4">
      <div class="col-lg-7">
        <div class="narrative">
          <p>FlightTracker OS is a pre-built Raspberry Pi image that has everything installed and configured for you - no command line required.</p>
          <p>Flash it to an SD card with <a href="https://www.raspberrypi.com/software/" target="_blank">Raspberry Pi Imager</a>, set your Wi-Fi details, flash, and boot.
          You can then log into the web installer and finish setup from your browser.</p>
          <p>32-bit and 64-bit images are available for Raspberry Pi 3, 4, and 5.</p>
          <p><a href="/os/">Find out more about FlightTracker OS →</a></p>
        </div>
        <div class="rpi-imager-btn-wrap mt-3">
          <a class="btn btn-rpi" href="rpi-imager://open?repo=https%3A%2F%2Fraw.githubusercontent.com%2FColinWaddell%2FFlightTracker-Image%2Frefs%2Fheads%2Fmain%2Fos_list.json">
            <img src="/images/Raspberry_Pi_Logo.svg" width="40">Click To Install With Raspberry Pi Imager
          </a>
        </div>
      </div>
      <div class="col-lg-5">
        <div class="card">
          <div class="card-header">The FlightTracker OS web installer</div>
          <div class="card-body p-2">
            <img src="/images/installer/web-installer.png" alt="FlightTracker OS web installer" loading="lazy" class="w-100 d-block">
          </div>
        </div>
      </div>
    </div>
  </div>

</section>

<section class="border-bottom">
  <div class="container">
    <h2 class="section-title">What it does</h2>

    {% include "feature-grid.njk" %}
  </div>

</section>

<section class="border-bottom">
  <div class="container">
    <h2 class="section-title">Display modes</h2>
    <div class="narrative">
        <p>FlightTracker has a few different ways of showing aircraft information.</p>
        <p>You can keep it simple and show the aircraft type and route, or switch to more telemetry-type data such as altitude, speed, and heading. Airport names can be shown in full or as three-letter IATA or four-letter ICAO codes along with the airline logo. Aircraft squawking an emergency (7500, 7600 or 7700) can be highlighted in its own colour.</p>
    </div>
    {% include "display-modes.njk" %}
  </div>
</section>

<section class="border-bottom">
  <div class="container">
    <h2 class="section-title">Web configuration</h2>
    <div class="row justify-content-center">
      <div class="col-lg-12">
        <div class="card">
          <div class="card-header">The web configuration interface</div>
          <div class="card-body p-2 bg-black">
            <video autoplay loop muted playsinline preload="metadata" class="w-100 d-block">
                <source src="/images/captures/web-config-ui.mp4" type="video/mp4">
                <source src="/images/captures/web-config-ui.webm" type="video/webm">
            </video>
          </div>
        </div>
      </div>
    </div>

    <div class="table-responsive mt-4">
      <table class="table webui-table">
        <thead>
          <tr>
            <th>Area</th>
            <th>What you can do</th>
          </tr>
        </thead>
        <tbody>
          <tr><td>Location</td><td>Set your location on a map (a simple radius, or an advanced bounding box)</td></tr>
          <tr><td>Themes</td><td>Choose a display theme</td></tr>
          <tr><td>Brightness</td><td>Adjust brightness</td></tr>
          <tr><td>Flight options</td><td>Configure flight display options</td></tr>
          <tr><td>Airport names</td><td>Set airport name behaviour, including ICAO 4-letter codes</td></tr>
          <tr><td>Track filters</td><td>Filter what you track - by altitude, aircraft type, and how long a plane can circle before it's dropped</td></tr>
          <tr><td>Data providers</td><td>Enable them, drag them into priority order and add API keys</td></tr>
          <tr><td>API limits</td><td>Set daily or monthly API call limits per provider</td></tr>
          <tr><td>Weather</td><td>Add your WeatherAPI.com key</td></tr>
          <tr><td>Image upload</td><td>Configure the image upload API key</td></tr>
          <tr><td>API usage</td><td>Watch API usage and manage the cached look-ups</td></tr>
          <tr><td>Logs &amp; status</td><td>View live logs and provider health on the status page</td></tr>
          <tr><td>Backup</td><td>Import and export a config backup</td></tr>
        </tbody>
      </table>
    </div>

    On first boot, FlightTracker shows a QR code on the matrix. Scan it with your phone and configure it from there.

    <div class="card">
      <div class="card-header">First boot - scan to configure</div>
      <div class="card-body p-2 bg-black">
        <img src="/images/captures/qr_code.png" alt="FlightTracker first boot QR code splash screen" loading="lazy" class="w-100 d-block">
      </div>
    </div>

  </div>
</section>

<section class="border-bottom">
  <div class="container">
    <h2 class="section-title">Themes</h2>

    <div class="narrative mb-4">
      <p>The theme system covers the full display, not just a few headline colours. Flight data, weather gradients, charts, labels, and idle screens all follow the selected theme.</p>
      <p>Four themes ship with the software - Default, Monochrome, Pastel, and a &ldquo;Classic (v1)&rdquo; theme that recreates the original colour palette.</p>
    </div>

    <div class="card mb-4">
      <div class="card-header">Cycling through the display themes</div>
      <div class="card-body p-2 bg-black">
        <video autoplay loop muted playsinline preload="metadata" class="w-100 d-block">
          <source src="/images/captures/themes.mp4" type="video/mp4">
          <source src="/images/captures/themes.webm" type="video/webm">
        </video>
      </div>
    </div>

    {% include "theme-swatches.njk" %}

    <div class="narrative mb-4">
      <p><em>Looking for a way to contribute? I'd love some help adding new themes.</em></p>
    </div>
  </div>
</section>

<section class="border-bottom">
  <div class="container">
    <h2 class="section-title">Weather and idle display</h2>
    <div class="narrative">
      <p>Aircraft are not always overhead.</p>
      <p>When FlightTracker has nothing useful to say about aircraft, it can show the time, date, and temperature. With an <a href="https://www.weatherapi.com/" target="_blank" rel="noopener noreferrer">WeatherAPI.com</a> key, it can also show current conditions, humidity, rainfall and forecast animations.</p>
      <p>The idle screen comes in selectable themes - a live conditions view with animated weather sprites, wind direction, sunrise and sunset times and the moon phase; a forecast view; or the classic layout.</p>
    </div>

    <div class="card">
      <div class="card-header">Idle screen - time, temperature, predicted rainfall, day and date</div>
      <div class="card-body p-2 bg-black">
        <img src="/images/captures/forecast.png" alt="Idle screen - time, temperature, day and date" loading="lazy" class="w-100 d-block">
      </div>
    </div>

    <div class="narrative">
      <p>The screen can be configured to dim throughout the night or even switch off.</p>
    </div>
  </div>
</section>

<section class="border-bottom">
  <div class="container">
    <h2 class="section-title">Satellite tracking</h2>
    <div class="narrative">
      <p>FlightTracker can also show satellite passes on an azimuth/elevation plot.</p>
      <p>It fetches <a href="https://en.wikipedia.org/wiki/Two-line_element_set">TLE data</a> from CelesTrak and works out when satellites are overhead.</p>
      <p>Passes are configurable from the web interface - pick satellites by NORAD ID, set a minimum elevation, cap how many run at once, and limit how long each pass stays on screen.</p>
    </div>

    <div class="card">
      <div class="card-header">ISS pass - azimuth/elevation plot with speed and altitude</div>
      <div class="card-body p-2 bg-black">
        <video autoplay loop muted playsinline preload="metadata" class="w-100 d-block">
          <source src="/images/captures/satellite-pass.mp4" type="video/mp4">
          <source src="/images/captures/satellite-pass.webm" type="video/webm">
        </video>
      </div>
    </div>
  </div>
</section>

<section>
  <div class="container">
    <h2 class="section-title">Data sources</h2>
    <p class="section-sub">FlightTracker mixes and matches data services. Enable any combination you like, put them in priority order, and it cascades down the chain - merging the results, falling back when a service has no answer, and quarantining anything temporarily offline.</p>
    <p class="section-sub">The provider manager handles the housekeeping too: per-provider daily or monthly API call limits, a usage page showing how many calls each source has taken, configurable cache durations for look-ups, and live/cached data inspectors.</p>

    <div class="table-responsive">
      <table class="table providers-table">
        <thead>
          <tr>
            <th>Provider</th>
            <th>Flight monitoring</th>
            <th>Routing and aircraft info</th>
            <th>Free or paid</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><a href="https://github.com/wiedehopf/tar1090" target="_blank">tar1090</a> / <a href="https://github.com/antirez/dump1090" target="_blank">dump1090</a></td>
            <td>&check;</td>
            <td>&mdash;</td>
            <td>Free (your own receiver)</td>
          </tr>
          <tr>
            <td><a href="https://opendata.adsb.fi" target="_blank" rel="noopener noreferrer">ADS-B.fi</a></td>
            <td>&check;</td>
            <td>&mdash;</td>
            <td>Free</td>
          </tr>
          <tr>
            <td><a href="https://adsb.lol" target="_blank" rel="noopener noreferrer">ADSB.lol</a></td>
            <td>&check;</td>
            <td>&mdash;</td>
            <td>Free</td>
          </tr>
          <tr>
            <td><a href="https://airplanes.live" target="_blank" rel="noopener noreferrer">airplanes.live</a></td>
            <td>&check;</td>
            <td>&mdash;</td>
            <td>Free</td>
          </tr>
          <tr>
            <td><a href="https://opensky-network.org" target="_blank" rel="noopener noreferrer">OpenSky Network</a></td>
            <td>&check;</td>
            <td>&mdash;</td>
            <td>Free (account required)</td>
          </tr>
          <tr>
            <td><a href="https://flyitalyadsb.com" target="_blank" rel="noopener noreferrer">FlyItalyADSB</a></td>
            <td>&check;</td>
            <td>&check;</td>
            <td>Free (free API key required)</td>
          </tr>
          <tr>
            <td><a href="https://pypi.org/project/FlightRadarAPI/" target="_blank">Flight Radar 24 (Free)</a></td>
            <td>&check;</td>
            <td>&check;</td>
            <td>Free (but limited)</td>
          </tr>
          <tr>
            <td><a href="https://fr24api.flightradar24.com/subscriptions-and-credits" target="_blank">Flight Radar 24 (Paid)</a></td>
            <td>&check;</td>
            <td>&check;</td>
            <td>Paid (subscription)</td>
          </tr>
          <tr>
            <td><a href="https://hexdb.io" target="_blank" rel="noopener noreferrer">hexdb.io</a></td>
            <td>&mdash;</td>
            <td>&check;</td>
            <td>Free</td>
          </tr>
          <tr>
            <td><a href="https://adsbdb.com" target="_blank" rel="noopener noreferrer">adsbdb.com</a></td>
            <td>&mdash;</td>
            <td>&check;</td>
            <td>Free</td>
          </tr>
          <tr>
            <td><a href="https://adsb.im" target="_blank" rel="noopener noreferrer">ADSB.im routes</a></td>
            <td>&mdash;</td>
            <td>&check;</td>
            <td>Free</td>
          </tr>
          <tr>
            <td><a href="https://www.aerodatabox.com" target="_blank" rel="noopener noreferrer">AeroDataBox</a></td>
            <td>&mdash;</td>
            <td>&check;</td>
            <td>Free tier, then paid</td>
          </tr>
          <tr>
            <td><a href="https://airlabs.co" target="_blank" rel="noopener noreferrer">AirLabs</a></td>
            <td>&mdash;</td>
            <td>&check;</td>
            <td>Free tier (1,000/month), then paid</td>
          </tr>
          <tr>
            <td><a href="https://www.flightaware.com/aeroapi/portal" target="_blank" rel="noopener noreferrer">FlightAware AeroAPI</a></td>
            <td>&mdash;</td>
            <td>&check;</td>
            <td>Paid (monthly credit)</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3 class="section-title">Weather and satellites</h3>
    <div class="narrative">
      <p><strong>Weather - <a href="https://www.weatherapi.com/" target="_blank" rel="noopener noreferrer">WeatherAPI.com</a> (free tier).</strong> With a free WeatherAPI.com key, FlightTracker shows temperature, humidity, rainfall and forecast animations on the idle screen. Weather uses the tracker's own location, and how often it refreshes is configurable.</p>
      <p><strong>Satellites - <a href="https://celestrak.org" target="_blank" rel="noopener noreferrer">CelesTrak</a> (free, no key).</strong> FlightTracker fetches <a href="https://en.wikipedia.org/wiki/Two-line_element_set">TLE data</a> from CelesTrak, works out when satellites are overhead, and plots their passes.</p>
  </div>
</section>

<script>
  (function () {
    var carousel = document.getElementById('hero-carousel');
    if (!carousel) return;
    var slides = carousel.querySelectorAll('.hero-carousel-slide');
    var dots = carousel.querySelectorAll('.hero-carousel-dot');
    var prev = carousel.querySelector('.hero-carousel-prev');
    var next = carousel.querySelector('.hero-carousel-next');
    var current = 0;
    var autoTimer = null;
    var AUTO_INTERVAL = 5000;

    function show(index) {
      // Pause any video in the outgoing slide
      var oldVideo = slides[current].querySelector('video');
      if (oldVideo) oldVideo.pause();

      slides[current].classList.remove('active');
      dots[current].classList.remove('active');
      current = (index + slides.length) % slides.length;
      slides[current].classList.add('active');
      dots[current].classList.add('active');

      // Play video if the new slide has one
      var newVideo = slides[current].querySelector('video');
      if (newVideo) {
        newVideo.currentTime = 0;
        newVideo.play().catch(function() {});
      }
    }

    function nextSlide() { show(current + 1); }
    function prevSlide() { show(current - 1); }

    function restartAuto() {
      clearInterval(autoTimer);
      autoTimer = setInterval(nextSlide, AUTO_INTERVAL);
    }

    prev.addEventListener('click', function () { prevSlide(); restartAuto(); });
    next.addEventListener('click', function () { nextSlide(); restartAuto(); });
    dots.forEach(function (dot, i) {
      dot.addEventListener('click', function () { show(i); restartAuto(); });
    });

    restartAuto();
  })();
</script>