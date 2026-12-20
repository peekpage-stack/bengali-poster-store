import { AlertCircle, Mail, Phone, MapPin, Clock, Sparkles } from 'lucide-react';

export default function Contact() {
  return (
    <div className="min-h-screen pb-16 sm:pb-20 bg-surface w-full max-w-full overflow-x-hidden">
      <div className="max-w-7xl mx-auto px-4 sm:px-8 lg:px-12 w-full">
        
        {/* Header */}
        <div className="py-6 sm:py-8 border-b border-surface-container max-w-3xl">
          <div className="inline-flex items-center gap-2 text-xs font-label uppercase tracking-widest text-primary font-bold">
            <Sparkles className="w-4 h-4" />
            <span>Curatorial Concierge</span>
          </div>
          <h1 className="font-headline text-3xl sm:text-5xl text-on-surface font-normal mt-2">
            Atelier Liaison & Salon Inquiries
          </h1>
          <p className="text-xs sm:text-sm font-body text-on-surface-variant mt-2 leading-relaxed">
            Whether you require bespoke framing dimensions for a heritage property, bulk curations for architectural studios, or provenance inquiries, our senior curators are at your disposal.
          </p>
        </div>

        {/* 2-Column Contact Architecture */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 my-8 sm:my-12 items-start">
          
          {/* Left Column: Form */}
          <div className="lg:col-span-7 p-5 sm:p-8 rounded-3xl bg-surface-container-low border border-surface-container shadow-subtle w-full max-w-full">
            <div className="flex items-start gap-3 rounded-2xl border border-outline-variant/50 bg-surface p-5 sm:p-6" role="status">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
              <div className="space-y-2">
                <h3 className="font-headline text-lg font-medium text-on-surface">Online inquiries are unavailable</h3>
                <p className="text-xs leading-relaxed text-on-surface-variant">
                  The inquiry service does not currently store or forward messages. We have disabled the form rather than report a submission that was not delivered.
                </p>
                <a href="mailto:curator@peekpage.com" className="inline-block text-xs font-semibold text-primary underline">
                  Email the studio
                </a>
              </div>
            </div>
          </div>

          {/* Right Column: Atelier Address & Hours */}
          <div className="lg:col-span-5 space-y-6 w-full max-w-full">
            <div className="p-6 sm:p-8 rounded-3xl bg-surface-container-low border border-surface-container space-y-5 sm:space-y-6">
              <div className="space-y-1">
                <span className="font-bengali text-xs sm:text-sm text-primary">কলকাতা স্টুডিও ও সংগ্রহশালা</span>
                <h3 className="font-headline text-xl sm:text-2xl text-on-surface font-normal">
                  PeekPage Atelier Studio
                </h3>
              </div>

              <div className="space-y-4 text-xs font-body text-on-surface-variant">
                <div className="flex items-start gap-3">
                  <MapPin className="w-4 h-4 text-primary mt-0.5 flex-shrink-0" />
                  <div>
                    <span className="block font-bold text-on-surface">Physical Address</span>
                    <p>Flat 4B, Heritage Mansions, 12 Southern Avenue, Lake Market, Kolkata, West Bengal 700029</p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <Phone className="w-4 h-4 text-primary mt-0.5 flex-shrink-0" />
                  <div>
                    <span className="block font-bold text-on-surface">Concierge Hotline</span>
                    <a href="tel:+9103324668910">+91 (033) 2466-8910 • Mon - Sat, 10 AM - 7 PM</a>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <Mail className="w-4 h-4 text-primary mt-0.5 flex-shrink-0" />
                  <div>
                    <span className="block font-bold text-on-surface">Curatorial Desk</span>
                    <a href="mailto:curator@peekpage.com">curator@peekpage.com</a>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <Clock className="w-4 h-4 text-primary mt-0.5 flex-shrink-0" />
                  <div>
                    <span className="block font-bold text-on-surface">Salon Visit Appointments</span>
                    <p>Private gallery viewing by prior appointment only.</p>
                  </div>
                </div>
              </div>
            </div>
          </div>

        </div>

      </div>
    </div>
  );
}
