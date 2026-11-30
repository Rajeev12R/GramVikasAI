from django.core.management.base import BaseCommand
from advisory.schemes_data import SCHEME_REGISTRY
from operations.models import GovernmentScheme

class Command(BaseCommand):
    help = "Import the project's built-in government scheme registry into the editable scheme directory."

    def handle(self, *args, **options):
        created = updated = 0
        for item in SCHEME_REGISTRY:
            sectors = ", ".join(item.get("applicable_sectors", []))
            eligibility = "\n".join(item.get("key_eligibility", []))
            documents = "\n".join(item.get("required_documents", []))
            benefits = "\n".join(filter(None, [item.get("subsidy_details", ""), item.get("loan_type", ""), item.get("application_process", "")]))
            _, was_created = GovernmentScheme.objects.update_or_create(
                name=item["name"],
                defaults={
                    "short_description": f"Scheme administered by {item.get('ministry', 'the relevant government authority')}.",
                    "sectors": sectors,
                    "eligibility": eligibility,
                    "benefits": benefits,
                    "required_documents": documents,
                    "official_url": item.get("official_portal", ""),
                    "is_active": True,
                },
            )
            created += int(was_created)
            updated += int(not was_created)
        self.stdout.write(self.style.SUCCESS(f"Scheme directory ready: {created} created, {updated} updated."))
