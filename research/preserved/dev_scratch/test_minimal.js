var connected = true;
var html = 
          '<div class="card">' +
          '<div class="card-head">' +
          '<div class="card-title">Live Job Monitoring</div>' +
          "</div>" +
          '<div class="card-content" id="ibm-job-monitor">') +
          (true
            ? '<p>Submit a circuit to see job status here.</p>'
            : '<p>Connect to IBM Quantum first.</p>') +
          "</div>" +
          "</div>";